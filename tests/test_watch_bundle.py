import copy
import hashlib
import io
import plistlib
import unittest
from unittest.mock import patch
import zipfile

import watch_bundle as v

PATH = "/PublicStaging/FreeWatch-37.1-" + "0" * 32 + ".ipcc"
INFO = {"CFBundleDeviceFamily": "Watch", "CFBundleIdentifier": "com.apple.Free_fr",
        "CFBundleVersion": "37.1"}
BASE = {"watch_product": v.WATCH, "watch_os": v.WATCH_OS, "relay_cleanup_verified": True,
        "iphone": {"active_bundles": v.PHONE_BASELINE, "radio_readiness": "ready"},
        "watch": {"active_bundles": v.WATCH_BASELINE, "radio_readiness": "not_ready",
                  "iccid_present": {"status": "missing"}}}


def archive(info=INFO, bad_path=None):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr("Payload/", b"")
        z.writestr("Payload/Free_fr.bundle/", b"")
        z.writestr("Payload/Free_fr.bundle/Info.plist", plistlib.dumps(info))
        for i in range(42):
            z.writestr(f"Payload/Free_fr.bundle/d{i}/", b"")
        for i in range(113):
            z.writestr(f"Payload/Free_fr.bundle/f{i}", b"data")
        if bad_path:
            z.writestr(bad_path, b"bad")
    return stream.getvalue()


class FakeAfc:
    def __init__(self):
        self.dirs = {"/PublicStaging"}
        self.files = {"/PublicStaging/existing": b"untouched"}
        self.bad_readback = False
        self.removed = []

    def exists(self, path):
        return path in self.dirs or path in self.files

    def makedirs(self, path):
        self.dirs.add(path)

    def set_file_contents(self, path, data):
        self.files[path] = data

    def get_file_contents(self, path):
        return b"bad" if self.bad_readback else self.files[path]

    def rm(self, path):
        self.removed.append(path)
        self.dirs = {x for x in self.dirs if x != path and not x.startswith(path + "/")}
        self.files = {x:y for x,y in self.files.items() if not x.startswith(path + "/")}
        return []


class FakeInstall:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.requests = []

    def send_plist(self, data):
        self.requests.append(data)

    def recv_plist(self):
        item = next(self.replies)
        if isinstance(item, Exception):
            raise item
        return item


class Tests(unittest.TestCase):
    def checked(self, raw):
        with patch.object(v, "SHA256", hashlib.sha256(raw).hexdigest()), patch.object(v, "PACKAGE_SIZE", len(raw)):
            return v.validate_archive(raw)

    def test_exact_watch_inventory(self):
        files, dirs = self.checked(archive())
        self.assertEqual(len(files), 114)
        self.assertEqual(len(dirs), 44)

    def test_digest_mismatch(self):
        with self.assertRaises(v.QualificationError):
            v.validate_archive(archive())

    def test_wrong_family_rejected(self):
        with self.assertRaises(v.QualificationError):
            self.checked(archive({**INFO, "CFBundleDeviceFamily": "iPhone"}))

    def test_path_escape_rejected(self):
        with self.assertRaises(v.QualificationError):
            self.checked(archive(bad_path="Payload/Free_fr.bundle/../bad"))

    def test_no_plan_baseline_required(self):
        v.require_baseline(BASE)
        invalid = copy.deepcopy(BASE)
        invalid["watch"]["iccid_present"] = {"status": "ok"}
        with self.assertRaises(v.QualificationError):
            v.require_baseline(invalid)

    def test_wrong_watch_rejected(self):
        invalid = copy.deepcopy(BASE)
        invalid["watch_product"] = "Watch6,1"
        with self.assertRaises(v.QualificationError):
            v.require_baseline(invalid)

    def test_stage_roundtrip_and_cleanup(self):
        afc = FakeAfc()
        report = v.stage_package(afc, PATH, {"Payload/test": b"test"}, ["Payload"])
        self.assertEqual(report["files_verified"], 1)
        self.assertTrue(v.cleanup(afc, PATH))
        self.assertFalse(afc.exists(PATH))
        self.assertEqual(afc.files["/PublicStaging/existing"], b"untouched")

    def test_missing_native_staging_root_rejected(self):
        afc = FakeAfc()
        afc.dirs.clear()
        with self.assertRaises(v.QualificationError):
            v.stage_package(afc, PATH, {}, [])
        self.assertEqual(afc.removed, [])
        self.assertFalse(afc.exists(PATH))

    def test_existing_stage_never_deleted(self):
        afc = FakeAfc()
        afc.makedirs(PATH)
        with self.assertRaises(v.QualificationError):
            v.stage_package(afc, PATH, {}, [])
        self.assertTrue(afc.exists(PATH))
        self.assertEqual(afc.removed, [])

    def test_readback_failure_cleans_owned_directory(self):
        afc = FakeAfc()
        afc.bad_readback = True
        with self.assertRaises(v.QualificationError):
            v.stage_package(afc, PATH, {"Payload/test": b"test"}, ["Payload"])
        self.assertFalse(afc.exists(PATH))
        self.assertEqual(afc.removed, [PATH])

    def test_cleanup_root_forbidden(self):
        afc = FakeAfc()
        with self.assertRaises(v.QualificationError):
            v.cleanup(afc, "/PublicStaging")
        self.assertEqual(afc.removed, [])

    def test_native_complete_is_not_watch_confirmation(self):
        service = FakeInstall([{"PercentComplete": 50}, {"Status": "Complete"}])
        result = v.request_install(service, PATH, lambda *a, **k: None)
        self.assertEqual(result, "complete")
        self.assertEqual(service.requests, [{"Command": "Install", "ClientOptions": {
            "PackageType": "CarrierBundle"}, "PackagePath": PATH}])

    def test_native_rejection_no_retry(self):
        service = FakeInstall([{"Error": "InstallationFailed"}])
        self.assertEqual(v.request_install(service, PATH, lambda *a, **k: None), "rejected")
        self.assertEqual(len(service.requests), 1)

    def test_native_timeout_no_retry(self):
        service = FakeInstall([TimeoutError()])
        with self.assertRaises(TimeoutError):
            v.request_install(service, PATH, lambda *a, **k: None)
        self.assertEqual(len(service.requests), 1)


if __name__ == "__main__":
    unittest.main()
