"""Read-only status probe for an already trusted Watch via USB CompanionProxy."""
from __future__ import annotations

import argparse
import json
import re
import socket
import subprocess
import sys
import time

LOCKDOWN_PORT = 62078
LOCKDOWN_SERVICE = "com.apple.mobile.lockdownd"


class ProbeError(RuntimeError):
    pass


def numeric_version(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]{1,5}){0,3}", value):
        raise ProbeError("Invalid version")
    return value


def normalize_bundle_info(value):
    entries = value if isinstance(value, list) else [value]
    if not entries:
        raise ProbeError("No bundle entries")
    output = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ProbeError("Invalid bundle entry")
        identifier = entry.get("CFBundleIdentifier")
        if not isinstance(identifier, str) or not re.fullmatch(r"com\.apple\.[A-Za-z0-9_.-]{1,80}", identifier):
            raise ProbeError("Invalid bundle identifier")
        version = numeric_version(entry.get("CFBundleVersion"))
        output.add((identifier, version))
    return [{"bundle_id": identifier, "version": version}
            for identifier, version in sorted(output)]


def read_status(watch, expected_watch, expected_bundle, expected_version):
    if not watch.paired or watch.product_type != expected_watch:
        raise ProbeError("Watch target or trust not established")
    bundles = normalize_bundle_info(watch.get_value(key="CarrierBundleInfoArray"))
    confirmation = normalize_bundle_info(watch.get_value(key="CarrierBundleInfo"))
    if bundles != confirmation:
        raise ProbeError("Carrier sources disagree")
    baseband = numeric_version(watch.get_value(key="BasebandVersion"))
    os_version = numeric_version(watch.product_version)
    wireless = None
    try:
        prefs = watch.get_value(domain="com.apple.mobile.wireless_lockdown")
        if isinstance(prefs, dict) and isinstance(prefs.get("EnableWifiConnections"), bool):
            wireless = prefs["EnableWifiConnections"]
    except Exception:
        pass  # An optional diagnostic does not establish a negative result.
    return {
        "watch_product": expected_watch,
        "watch_os": os_version,
        "baseband_version": baseband,
        "active_bundles": bundles,
        "carrier_sources_agree": True,
        "wireless_lockdown_enabled": wireless,
        "expected_bundle_present": {"bundle_id": expected_bundle, "version": expected_version} in bundles,
        "lte_certified": False,
    }



def read_observation(device, key, decoder):
    """Keep missing values distinct from invalid responses and failed queries."""
    try:
        value = device.get_value(key=key)
    except (TimeoutError, OSError):
        raise
    except Exception as exc:
        status = "missing" if type(exc).__name__ == "MissingValueError" else "query_failed"
        return {"value": None, "status": status}
    if value is None or value == "":
        return {"value": None, "status": "empty"}
    try:
        return {"value": decoder(value), "status": "ok"}
    except ProbeError:
        return {"value": None, "status": "invalid"}


def known_status(*allowed):
    def decode(value):
        if not isinstance(value, str) or value not in allowed:
            raise ProbeError("Unrecognized status")
        return value
    return decode


def identity_present(value):
    # Validate decimal ICCID shape without exporting the subscriber identifier.
    # A status string such as "No SIM" is not evidence of an ICCID.
    if not isinstance(value, str) or not re.fullmatch(r"89[0-9]{17,18}", value.strip()):
        raise ProbeError("Invalid ICCID format")
    return True


def optional_bundles(value):
    if isinstance(value, list) and not value:
        return []
    return normalize_bundle_info(value)


def read_radio_snapshot(device):
    """Read independent observations without requiring a healthy modem."""
    if not device.paired:
        raise ProbeError("Device trust not established")
    fields = {
        "baseband_status": ("BasebandStatus", known_status("BBInfoAvailable", "BBNotReady")),
        "baseband_version": ("BasebandVersion", numeric_version),
        "sim_status": ("SIMStatus", known_status("kCTSIMSupportSIMStatusReady",
                                                "kCTSIMSupportSIMStatusNotReady")),
        "iccid_present": ("IntegratedCircuitCardIdentity", identity_present),
        "carrier_array": ("CarrierBundleInfoArray", optional_bundles),
        "carrier_info": ("CarrierBundleInfo", optional_bundles),
    }
    result = {name: read_observation(device, key, decode)
              for name, (key, decode) in fields.items()}
    a, b = result["carrier_array"], result["carrier_info"]
    agrees = a["value"] == b["value"] if a["status"] == b["status"] == "ok" else None
    result["carrier_sources_agree"] = agrees
    result["active_bundles"] = a["value"] if agrees is True else None
    bb = result["baseband_status"]["value"]
    sim = result["sim_status"]["value"]
    if bb == "BBNotReady" or sim == "kCTSIMSupportSIMStatusNotReady":
        readiness = "not_ready"
    elif (bb == "BBInfoAvailable" and sim == "kCTSIMSupportSIMStatusReady"
          and result["iccid_present"]["value"] is True):
        readiness = "ready"
    else:
        readiness = "indeterminate"
    result["radio_readiness"] = readiness
    result["lte_certified"] = False
    return result


def probe(phone, proxy, connect_watch, expected_phone, expected_watch,
          expected_bundle, expected_version, settle=time.sleep, readiness=False):
    if not phone.paired or phone.product_type != expected_phone:
        raise ProbeError("iPhone target or trust not established")
    phone_snapshot = read_radio_snapshot(phone) if readiness else None
    devices = proxy.list()
    if not isinstance(devices, list) or len(devices) != 1 or not isinstance(devices[0], str):
        raise ProbeError("Expected exactly one registered Watch")
    port = proxy.start_forwarding_service_port(LOCKDOWN_PORT, LOCKDOWN_SERVICE)
    if type(port) is not int or not 1 <= port <= 65535:
        raise ProbeError("Forwarding not established")
    watch = None
    try:
        settle(0.2)
        watch = connect_watch(devices[0], port)
        if readiness:
            if not watch.paired or watch.product_type != expected_watch:
                raise ProbeError("Watch target or trust not established")
            snapshot = read_radio_snapshot(watch)
            bundles = snapshot["active_bundles"]
            snapshot["expected_bundle_present"] = (
                {"bundle_id": expected_bundle, "version": expected_version} in bundles
                if bundles is not None else None
            )
            result = {"iphone": phone_snapshot, "watch": snapshot,
                      "watch_product": expected_watch,
                      "watch_os": numeric_version(watch.product_version),
                      "lte_certified": False}
        else:
            result = read_status(watch, expected_watch, expected_bundle, expected_version)
    finally:
        try:
            if watch is not None:
                watch.close()
        finally:
            reply = proxy.stop_forwarding_service_port(LOCKDOWN_PORT)
            if not isinstance(reply, dict) or reply.get("Error"):
                raise ProbeError("Forwarding cleanup not confirmed")
    result["relay_cleanup_verified"] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phone-product", default="iPhone9,1")
    parser.add_argument("--watch-product", default="Watch5,11")
    parser.add_argument("--bundle", default="com.apple.Free_fr")
    parser.add_argument("--version", default="37.1")
    parser.add_argument("--readiness", action="store_true",
                        help="Compare modem and SIM observations, including degraded states")
    args = parser.parse_args()
    try:
        from pymobiledevice3.lockdown import create_using_usbmux
        from pymobiledevice3.services.companion import CompanionProxyService
        socket.setdefaulttimeout(6)
        ids = subprocess.check_output(["idevice_id", "-l"], text=True, timeout=5).split()
        if len(ids) != 1:
            raise ProbeError("Expected exactly one USB iPhone")
        with create_using_usbmux(serial=ids[0], connection_type="USB", autopair=False,
                                 label="FreeWatch read-only carrier check") as phone:
            with CompanionProxyService(phone) as proxy:
                def connect(identifier, port):
                    return create_using_usbmux(serial=ids[0], identifier=identifier,
                                               port=port, connection_type="USB",
                                               autopair=False,
                                               label="FreeWatch read-only carrier check")
                result = probe(phone, proxy, connect, args.phone_product, args.watch_product,
                               args.bundle, numeric_version(args.version),
                               readiness=args.readiness)
        print(json.dumps(result, sort_keys=True))
    except Exception as exc:
        # Never emit raw device responses, pair records or identifying data.
        print(json.dumps({"error_class": type(exc).__name__}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
