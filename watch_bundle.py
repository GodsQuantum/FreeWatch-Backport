"""Native Watch-only carrier package staging and verification.

Extracted from the hardware-qualified v5.2 path. No signature bypass,
device identity changes, or operator authentication changes.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
from pathlib import PurePosixPath
import plistlib
import re
import stat
import time
import zipfile

from watch_status import probe

SHA256 = "1966879ab3b7fc17661a4415a9148947bb12d03466ee8b38ff8709f593d43666"
PACKAGE_SIZE = 64930
PHONE = "iPhone9,1"
PHONE_OS = "15.8.8"
WATCH = "Watch5,11"
WATCH_OS = "10.6.2"
WATCH_BASELINE = [{"bundle_id": "com.apple.Unknown", "version": "28.0"}]
PHONE_BASELINE = [{"bundle_id": "com.apple.Free_fr", "version": "50.0.1"}]
TARGET = {"bundle_id": "com.apple.Free_fr", "version": "37.1"}
INSTALL_SERVICE = "com.apple.mobile.installation_proxy"
ROOT = "/PublicStaging"

class QualificationError(RuntimeError):
    pass



def emit(stage, **fields):
    print(json.dumps({"stage": stage, "utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                      **fields}, sort_keys=True), flush=True)



def validate_archive(raw):
    if len(raw) != PACKAGE_SIZE or hashlib.sha256(raw).hexdigest() != SHA256:
        raise QualificationError("Original Apple IPCC digest or size mismatch")
    files, dirs = {}, set()
    seen = set()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(x.file_size for x in z.infolist()) > 4 * 1024 * 1024:
            raise QualificationError("Archive expanded size exceeds bound")
        if z.testzip() is not None:
            raise QualificationError("Invalid archive CRC")
        for entry in z.infolist():
            name = entry.filename.rstrip("/")
            parts = name.split("/")
            if (not name or name.startswith("/") or "\\" in name or
                    any(p in ("", ".", "..") for p in parts) or name in seen or
                    not (name == "Payload" or name == "Payload/Free_fr.bundle" or
                         name.startswith("Payload/Free_fr.bundle/"))):
                raise QualificationError("Unexpected archive path")
            seen.add(name)
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if mode not in (0, stat.S_IFDIR if entry.is_dir() else stat.S_IFREG):
                raise QualificationError("Unexpected archive file type")
            if entry.is_dir():
                dirs.add(name)
            else:
                files[name] = z.read(entry)
            dirs.update(str(parent) for parent in PurePosixPath(name).parents
                        if str(parent) != ".")
    if len(files) != 114 or len(dirs) != 44 or set(files) & dirs:
        raise QualificationError("Unexpected package inventory")
    info = plistlib.loads(files["Payload/Free_fr.bundle/Info.plist"])
    if (info.get("CFBundleDeviceFamily"), info.get("CFBundleIdentifier"),
            str(info.get("CFBundleVersion"))) != ("Watch", TARGET["bundle_id"], TARGET["version"]):
        raise QualificationError("Not the expected Watch-only carrier bundle")
    return files, sorted(dirs, key=lambda p: (p.count("/"), p))



def require_baseline(snapshot):
    phone, watch = snapshot["iphone"], snapshot["watch"]
    if (snapshot.get("watch_product") != WATCH or snapshot.get("watch_os") != WATCH_OS or
            snapshot.get("relay_cleanup_verified") is not True):
        raise QualificationError("Wrong or untrusted Watch")
    if (phone.get("active_bundles") != PHONE_BASELINE or
            phone.get("radio_readiness") != "ready"):
        raise QualificationError("Unexpected iPhone carrier or SIM state")
    if (watch.get("active_bundles") != WATCH_BASELINE or
            watch.get("iccid_present", {}).get("status") not in ("missing", "empty") or
            watch.get("radio_readiness") != "not_ready"):
        raise QualificationError("Watch not at the agreed no-plan baseline")



def stage_package(afc, path, files, dirs):
    if not re.fullmatch(r"/PublicStaging/FreeWatch-37\.1-[a-f0-9]{32}\.ipcc", path):
        raise QualificationError("Invalid isolated staging directory")
    if not afc.exists(ROOT):
        raise QualificationError("Native staging root unavailable")
    if afc.exists(path):
        raise QualificationError("Staging directory already exists")
    # Only our unique child directory is removable. Never remove PublicStaging.
    afc.makedirs(path)
    try:
        for directory in dirs:
            afc.makedirs(path + "/" + directory)
        for name, content in files.items():
            afc.set_file_contents(path + "/" + name, content)
        for name, content in files.items():
            if afc.get_file_contents(path + "/" + name) != content:
                raise QualificationError("AFC readback mismatch")
    except BaseException:
        cleanup(afc, path)
        raise
    return {"files_verified": len(files), "directories": len(dirs),
            "unpacked_bytes": sum(map(len, files.values()))}



def cleanup(afc, path):
    if not re.fullmatch(r"/PublicStaging/FreeWatch-37\.1-[a-f0-9]{32}\.ipcc", path):
        raise QualificationError("Refusing cleanup outside owned staging directory")
    if afc.exists(path):
        remaining = afc.rm(path)
        if remaining or afc.exists(path):
            raise QualificationError("Staging cleanup failed")
    return True



def request_install(service, path, emit_result=emit, deadline_s=90):
    # Standard installation_proxy request; no special bypass flags.
    service.send_plist({"Command": "Install", "ClientOptions": {"PackageType": "CarrierBundle"},
                        "PackagePath": path})
    start = time.monotonic()
    for _ in range(100):
        if time.monotonic() - start > deadline_s:
            break
        reply = service.recv_plist()
        if not isinstance(reply, dict):
            break
        err = reply.get("Error")
        if err:
            value = err if isinstance(err, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", err) else "DeviceError"
            emit_result("native_install", result="rejected", error=value)
            return "rejected"
        if reply.get("Status") == "Complete":
            emit_result("native_install", result="complete")
            return "complete"
    raise QualificationError("No terminal native installation result; do not retry")



def snapshot(phone, serial):
    from pymobiledevice3.lockdown import create_using_usbmux
    from pymobiledevice3.services.companion import CompanionProxyService
    with CompanionProxyService(phone) as proxy:
        def connect(identifier, port):
            return create_using_usbmux(serial=serial, identifier=identifier, port=port,
                                       connection_type="USB", autopair=False,
                                       label="FreeWatch Watch status")
        return probe(phone, proxy, connect, PHONE, WATCH, TARGET["bundle_id"],
                     TARGET["version"], readiness=True)
