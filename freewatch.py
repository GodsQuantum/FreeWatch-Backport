#!/usr/bin/env python3
"""FreeWatch-Backport 5.3: one local, explicitly authorized workflow."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys
import time
import urllib.request
import uuid

import phone_profile as profile
import watch_bundle as bundle

VERSION = "5.3.0"
WATCH_URL = ("https://updates.cdn-apple.com/20251211/carrierbundles/"
             "032-23063/E40FE849-F79E-43C0-8D17-0B83A9C34F7D/Free_fr_Watch.ipcc")
DONOR_URL = ("https://updates.cdn-apple.com/20251211/carrierbundles/"
             "089-43712/4F5CA572-0BC9-4B4A-995C-8FAE4F6D78AC/Free_fr_iPhone.ipcc")
DONOR_SIZE = 62941
REMOTE_PREFIX = "/var/mobile/Library/FreeWatchBackport."
REMOTE_PATTERN = re.compile(re.escape(REMOTE_PREFIX) + r"[A-Za-z0-9]{6,32}")
LOCK = "/var/mobile/Library/FreeWatchBackport.lock"
SCRIPT = Path(__file__).with_name("reload_commcenter.sh")
PATH_PREFIX = ("PATH=/var/jb/usr/bin:/var/jb/usr/sbin:/var/jb/bin:/var/jb/sbin:"
               "/usr/bin:/usr/sbin:/bin:/sbin; export PATH; ")
Q = shlex.quote


class WorkflowError(RuntimeError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise WorkflowError("Unexpected Apple download redirect")


def fetch_exact(url, size, sha):
    # Only the two fixed Apple-hosted resources; no arbitrary download input.
    if (url, size, sha) not in (
        (WATCH_URL, bundle.PACKAGE_SIZE, bundle.SHA256),
        (DONOR_URL, DONOR_SIZE, profile.DONOR_SHA),
    ):
        raise WorkflowError("Unqualified resource")
    with urllib.request.build_opener(NoRedirect()).open(url, timeout=30) as response:
        if response.status != 200 or response.geturl() != url:
            raise WorkflowError("Unexpected download response")
        raw = response.read(size + 1)
    if len(raw) != size or hashlib.sha256(raw).hexdigest() != sha:
        raise WorkflowError("Download size or digest mismatch")
    return raw


def unique_usb_phone():
    ids = subprocess.check_output(["idevice_id", "-l"], text=True, timeout=5).split()
    if len(ids) != 1 or not re.fullmatch(r"[A-Za-z0-9-]{16,80}", ids[0]):
        raise WorkflowError("Connect exactly one already trusted USB iPhone")
    return ids[0]


@contextmanager
def phone_client(serial):
    from pymobiledevice3.lockdown import create_using_usbmux
    socket.setdefaulttimeout(15)
    with create_using_usbmux(serial=serial, connection_type="USB", autopair=False,
                             label="FreeWatch local workflow") as phone:
        if (not phone.paired or phone.product_type != bundle.PHONE or
                phone.product_version != bundle.PHONE_OS):
            raise WorkflowError("Unsupported or untrusted iPhone")
        yield phone


def read_snapshot(serial):
    with phone_client(serial) as phone:
        report = bundle.snapshot(phone, serial)
    if report.get("watch_product") != bundle.WATCH or report.get("watch_os") != bundle.WATCH_OS:
        raise WorkflowError("Unsupported Watch")
    return report


def already_ready(report):
    return (report.get("relay_cleanup_verified") is True and
            report["iphone"].get("active_bundles") == bundle.PHONE_BASELINE and
            report["iphone"].get("radio_readiness") == "ready" and
            report["watch"].get("active_bundles") == [bundle.TARGET] and
            report["watch"].get("radio_readiness") == "ready" and
            report["watch"].get("iccid_present", {}).get("value") is True)


def need_install(report):
    """Refuse an active/unknown plan; an existing correct bundle is reusable."""
    if (report.get("relay_cleanup_verified") is not True or
            report.get("watch_product") != bundle.WATCH or
            report.get("watch_os") != bundle.WATCH_OS or
            report["iphone"].get("active_bundles") != bundle.PHONE_BASELINE or
            report["iphone"].get("radio_readiness") != "ready"):
        raise WorkflowError("Unqualified phone/Watch state")
    watch = report["watch"]
    if (watch.get("iccid_present", {}).get("status") not in ("missing", "empty") or
            watch.get("radio_readiness") not in ("not_ready", "indeterminate") or
            watch.get("sim_status", {}).get("value") == "kCTSIMSupportSIMStatusReady"):
        raise WorkflowError("An active or uncertain cellular plan must not be modified")
    if watch.get("active_bundles") == [bundle.TARGET]:
        return False
    if watch.get("active_bundles") != bundle.WATCH_BASELINE:
        raise WorkflowError("Unexpected Watch carrier bundle")
    return True


def valid_remote_dir(path):
    if not isinstance(path, str) or not REMOTE_PATTERN.fullmatch(path):
        raise WorkflowError("Invalid recovery directory")
    return path


class UsbSsh:
    """One loopback-only temporary USB SSH transport, with existing host trust."""
    def __init__(self, serial, port, alias, identity_file=None, known_hosts_file=None):
        self.serial, self.port, self.alias = serial, port, alias
        self.identity_file = Path(identity_file).expanduser() if identity_file else None
        self.known_hosts_file = Path(known_hosts_file).expanduser() if known_hosts_file else None
        for path in (self.identity_file, self.known_hosts_file):
            if path is not None and (not path.is_file() or any(c in str(path) for c in ('\n', '\r', '\x00', '\"'))):
                raise WorkflowError("Invalid local SSH configuration file")
        self.proc = None
        if not 1024 <= port <= 65535 or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", alias):
            raise WorkflowError("Invalid USB SSH options")

    def __enter__(self):
        # Never connect to a pre-existing, potentially unrelated listener.
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", self.port))
        self.proc = subprocess.Popen(
            ["iproxy", "--local", "--source", "127.0.0.1", "--udid", self.serial,
             f"{self.port}:22"], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                if self.proc.poll() is not None:
                    raise WorkflowError("USB SSH forwarding failed")
                try:
                    with socket.create_connection(("127.0.0.1", self.port), timeout=0.2):
                        return self
                except OSError:
                    time.sleep(0.1)
            raise WorkflowError("USB SSH forwarding unavailable")
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()

    def command(self, remote, interactive=False):
        command = ["ssh", "-F", "/dev/null", "-o", "StrictHostKeyChecking=yes",
                   "-o", "HostKeyAlias=" + self.alias,
                   "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
                   "-o", "ClearAllForwardings=yes"]
        if self.identity_file is not None:
            command.extend(["-i", str(self.identity_file), "-o", "IdentitiesOnly=yes"])
        if self.known_hosts_file is not None:
            command.extend(["-o", 'UserKnownHostsFile="' + str(self.known_hosts_file) + '"'])
        command.extend(["-p", str(self.port), "-tt" if interactive else "-T",
                        "mobile@127.0.0.1", PATH_PREFIX + remote])
        return command

    def read(self, remote, data=None, limit=1 << 20):
        result = subprocess.run(self.command(remote), input=data,
                                capture_output=True, timeout=20, check=True)
        if len(result.stdout) > limit:
            raise WorkflowError("Unexpected SSH response size")
        return result.stdout

    def interactive(self, remote):
        return subprocess.run(self.command(remote, interactive=True), check=False).returncode

    def read_original(self):
        raw = self.read("test -f " + Q(profile.OVERLAY) + " && test ! -L " +
                        Q(profile.OVERLAY) + " && cat " + Q(profile.OVERLAY), limit=65536)
        return profile.verified(raw, profile.BASE_SHA)

    def verify_target(self):
        if self.read("uname -m; id -u", limit=80).decode().split() != [bundle.PHONE, "501"]:
            raise WorkflowError("SSH does not reach the expected phone/user")

    def no_pending_recovery(self):
        self.read("test ! -e " + Q(LOCK) + " && test ! -L " + Q(LOCK))

    def stage_profile(self, base, candidate):
        profile.verified(base, profile.BASE_SHA)
        profile.verified(candidate, profile.CANDIDATE_SHA)
        self.no_pending_recovery()
        if self.read_original() != base:
            raise WorkflowError("Phone overlay changed")
        directory = valid_remote_dir(self.read(
            "umask 077; mktemp -d " + Q(REMOTE_PREFIX + "XXXXXX"), limit=128).decode().strip())
        print("Recovery directory:", directory, flush=True)
        try:
            script = SCRIPT.read_bytes()
            # Preserve the original overlay's permissions on the device.
            self.read("cp -p " + Q(profile.OVERLAY) + " " + Q(directory + "/original.plist"))
            for name, data in (("candidate.plist", candidate), ("reload_commcenter.sh", script)):
                self.read("umask 077; cat > " + Q(directory + "/" + name), data=data)
            for name, expected in (
                ("original.plist", profile.BASE_SHA),
                ("candidate.plist", profile.CANDIDATE_SHA),
                ("reload_commcenter.sh", hashlib.sha256(script).hexdigest()),
            ):
                value = self.read("sha256sum " + Q(directory + "/" + name), limit=512)
                if value.decode().split()[0] != expected:
                    raise WorkflowError("Recovery file readback mismatch")
            self.read("/var/jb/usr/bin/sh -n " + Q(directory + "/reload_commcenter.sh"))
            return directory
        except BaseException:
            # No transaction was started. Preserve files for explicit diagnosis.
            print("Staging incomplete; no CommCenter change requested.", file=sys.stderr)
            raise

    def cleanup(self, directory):
        valid_remote_dir(directory)
        self.no_pending_recovery()
        self.read_original()
        paths = [Q(directory + "/" + name) for name in
                 ("original.plist", "candidate.plist", "reload_commcenter.sh")]
        self.read("rm -f -- " + " ".join(paths) + " && rmdir " + Q(directory))


def install_watch(serial, raw):
    from pymobiledevice3.services.afc import AfcService
    files, dirs = bundle.validate_archive(raw)
    path = "/PublicStaging/FreeWatch-37.1-" + uuid.uuid4().hex + ".ipcc"
    sent = False
    terminal = None
    with phone_client(serial) as phone:
        if not need_install(bundle.snapshot(phone, serial)):
            return
        with AfcService(phone) as afc:
            staged = bundle.stage_package(afc, path, files, dirs)
            bundle.emit("watch_staged", **staged)
            try:
                if not need_install(bundle.snapshot(phone, serial)):
                    return
                service = phone.start_lockdown_service(bundle.INSTALL_SERVICE)
                try:
                    sent = True
                    terminal = bundle.request_install(service, path)
                finally:
                    service.close()
            finally:
                if not sent or terminal in ("complete", "rejected"):
                    bundle.cleanup(afc, path)
                else:
                    bundle.emit("uncertain_native_result", retained_staging=path, retry=False)
    if terminal != "complete":
        raise WorkflowError("Native Watch installation rejected")
    report = read_snapshot(serial)
    if report["watch"].get("active_bundles") != [bundle.TARGET]:
        time.sleep(5)
        report = read_snapshot(serial)
    if report["watch"].get("active_bundles") != [bundle.TARGET]:
        raise WorkflowError("Watch bundle not verified; do not retry")
    bundle.emit("watch_bundle", verified=True, version="37.1")


def prepare(ssh):
    ssh.verify_target()
    base = ssh.read_original()
    watch_raw = fetch_exact(WATCH_URL, bundle.PACKAGE_SIZE, bundle.SHA256)
    bundle.validate_archive(watch_raw)
    donor_raw = fetch_exact(DONOR_URL, DONOR_SIZE, profile.DONOR_SHA)
    candidate = profile.build_profile(base, donor_raw)
    bundle.emit("preflight", result="PASS", original_profile_verified=True,
                candidate_profile_verified=True, original_watch_archive_verified=True,
                official_compatibility=False)
    return base, candidate, watch_raw


def apply(serial, ssh):
    report = read_snapshot(serial)
    if already_ready(report):
        bundle.emit("already_ready", changes=False, lte_certified=False)
        return 0
    needs_bundle = need_install(report)
    ssh.no_pending_recovery()
    base, candidate, watch_raw = prepare(ssh)
    current = read_snapshot(serial)
    if already_ready(current):
        bundle.emit("already_ready", changes=False, lte_certified=False)
        return 0
    needs_bundle = need_install(current)
    ssh.no_pending_recovery()
    if needs_bundle:
        if ssh.read_original() != base:
            raise WorkflowError("Original profile changed")
        install_watch(serial, watch_raw)
    # Reuse an already verified Watch bundle and preserve any existing eSIM.
    report = read_snapshot(serial)
    if need_install(report):
        raise WorkflowError("Expected Watch bundle not present")
    directory = ssh.stage_profile(base, candidate)
    rc = ssh.interactive("/var/jb/usr/bin/sh " +
                         Q(directory + "/reload_commcenter.sh") + " apply")
    if rc != 0:
        bundle.emit("recovery_retained", transaction=directory, retry=False)
        return 2
    ssh.read_original()
    after = read_snapshot(serial)
    print(json.dumps(after, sort_keys=True))
    if not already_ready(after):
        bundle.emit("activation_unverified", transaction=directory, retry=False)
        return 2
    ssh.cleanup(directory)
    bundle.emit("local_activation_and_stock_restore", result="PASS",
                lte_certified=False, user_radio_test_required=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--ssh-port", type=int, default=2222)
    parser.add_argument("--host-key-alias", default="freewatch-usb")
    parser.add_argument("--identity-file", type=Path, help="Existing local SSH private key path; never uploaded")
    parser.add_argument("--known-hosts-file", type=Path, help="Existing trusted SSH host-key file")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Read-only USB status; no SSH or download")
    sub.add_parser("check", help="Read-only profile and Apple archive preflight")
    change = sub.add_parser("apply", help="Install Watch bundle and run temporary phone transaction")
    change.add_argument("--ack-unsupported", action="store_true", required=True)
    change.add_argument("--confirm-no-plan", action="store_true", required=True,
                        help="Confirm the Watch has no active or pending cellular plan")
    recovery = sub.add_parser("restore", help="Restore stock phone profile from an interrupted transaction")
    recovery.add_argument("transaction")
    args = parser.parse_args()
    try:
        serial = unique_usb_phone()
        if args.command == "status":
            print(json.dumps(read_snapshot(serial), sort_keys=True))
            return 0
        with UsbSsh(serial, args.ssh_port, args.host_key_alias,
                    args.identity_file, args.known_hosts_file) as ssh:
            if args.command == "check":
                report = read_snapshot(serial)
                prepare(ssh)
                print(json.dumps(report, sort_keys=True))
                return 0
            if args.command == "restore":
                directory = valid_remote_dir(args.transaction)
                ssh.verify_target()
                # Verify the device-side script matches this distribution before running.
                remote = ssh.read("cat " + Q(directory + "/reload_commcenter.sh"), limit=32768)
                if remote != SCRIPT.read_bytes():
                    raise WorkflowError("Recovery script mismatch; preserve backup")
                rc = ssh.interactive("/var/jb/usr/bin/sh " +
                                     Q(directory + "/reload_commcenter.sh") + " restore")
                if rc == 0:
                    ssh.read_original()
                    print(json.dumps(read_snapshot(serial), sort_keys=True))
                    bundle.emit("stock_restore_verified", transaction=directory,
                                recovery_files_retained=True)
                return rc
            return apply(serial, ssh)
    except KeyboardInterrupt:
        bundle.emit("interrupted", retry=False)
        return 130
    except Exception as exc:
        # Do not export raw replies, SSH output, subscriber/device IDs or tracebacks.
        bundle.emit("stopped", error_class=type(exc).__name__, retry=False)
        return 1


if __name__ == "__main__":
    sys.exit(main())
