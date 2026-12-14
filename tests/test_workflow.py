import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import freewatch as f
import watch_bundle as b

BASELINE = {
    "watch_product": b.WATCH, "watch_os": b.WATCH_OS, "relay_cleanup_verified": True,
    "iphone": {"active_bundles": b.PHONE_BASELINE, "radio_readiness": "ready"},
    "watch": {"active_bundles": b.WATCH_BASELINE, "radio_readiness": "not_ready",
              "iccid_present": {"status": "missing", "value": None},
              "sim_status": {"value": "kCTSIMSupportSIMStatusNotReady"}},
}


def state(installed=False, ready=False):
    s = copy.deepcopy(BASELINE)
    if installed:
        s["watch"]["active_bundles"] = [b.TARGET]
    if ready:
        s["watch"].update(radio_readiness="ready",
                          iccid_present={"status": "ok", "value": True},
                          sim_status={"value": "kCTSIMSupportSIMStatusReady"})
    return s


class WorkflowTests(unittest.TestCase):
    def test_baseline_gate(self):
        self.assertTrue(f.need_install(state()))
        self.assertFalse(f.need_install(state(installed=True)))
        for s in (state(ready=True), state(installed=True, ready=True)):
            with self.assertRaises(f.WorkflowError):
                f.need_install(s)
        s = state()
        s["watch"]["sim_status"]["value"] = "kCTSIMSupportSIMStatusReady"
        with self.assertRaises(f.WorkflowError):
            f.need_install(s)

    def test_wrong_device_or_untrusted_relay(self):
        for key, value in (("watch_product", "Watch6,1"), ("watch_os", "11.0"),
                           ("relay_cleanup_verified", False)):
            s = state()
            s[key] = value
            with self.assertRaises(f.WorkflowError):
                f.need_install(s)

    def test_noop_when_already_ready(self):
        ssh = Mock()
        with patch.object(f, "read_snapshot", return_value=state(True, True)), \
             patch.object(f, "prepare") as prep:
            self.assertEqual(f.apply("fixture", ssh), 0)
        prep.assert_not_called()
        self.assertEqual(ssh.mock_calls, [])

    def run_flow(self, missing_bundle, rc=0, ready=True):
        before = state(not missing_bundle)
        installed = state(True)
        after = state(True, ready)
        snapshots = [before, before, installed, after]
        ssh = Mock()
        ssh.read_original.return_value = b"original"
        ssh.stage_profile.return_value = f.REMOTE_PREFIX + "ABCDEF"
        ssh.interactive.return_value = rc
        with patch.object(f, "read_snapshot", side_effect=snapshots), \
             patch.object(f, "prepare", return_value=(b"original", b"candidate", b"archive")), \
             patch.object(f, "install_watch") as install:
            result = f.apply("fixture", ssh)
        self.assertEqual(install.call_count, int(missing_bundle))
        ssh.stage_profile.assert_called_once_with(b"original", b"candidate")
        self.assertEqual(ssh.interactive.call_count, 1)
        return result, ssh

    def test_combined_success(self):
        rc, ssh = self.run_flow(True)
        self.assertEqual(rc, 0)
        ssh.cleanup.assert_called_once()

    def test_existing_bundle_is_reused(self):
        rc, ssh = self.run_flow(False)
        self.assertEqual(rc, 0)
        ssh.cleanup.assert_called_once()

    def test_failed_runtime_restore_preserves_recovery(self):
        rc, ssh = self.run_flow(True, rc=1)
        self.assertEqual(rc, 2)
        ssh.cleanup.assert_not_called()

    def test_missing_iccid_after_restore_preserves_recovery(self):
        rc, ssh = self.run_flow(False, ready=False)
        self.assertEqual(rc, 2)
        ssh.cleanup.assert_not_called()

    def test_uncertain_install_never_starts_phone_patch(self):
        ssh = Mock()
        ssh.read_original.return_value = b"original"
        with patch.object(f, "read_snapshot", return_value=state()), \
             patch.object(f, "prepare", return_value=(b"original", b"candidate", b"archive")), \
             patch.object(f, "install_watch", side_effect=f.WorkflowError("uncertain")):
            with self.assertRaises(f.WorkflowError):
                f.apply("fixture", ssh)
        ssh.stage_profile.assert_not_called()

    def test_download_allowlist(self):
        with self.assertRaises(f.WorkflowError):
            f.fetch_exact("https://example.invalid/anything", 1, "a" * 64)

    def test_recovery_directory_validation(self):
        self.assertEqual(f.valid_remote_dir(f.REMOTE_PREFIX + "ABCDEF"),
                         f.REMOTE_PREFIX + "ABCDEF")
        for value in ("/tmp/x", f.REMOTE_PREFIX + "../x", f.REMOTE_PREFIX + "ABCDEF;echo"):
            with self.assertRaises(f.WorkflowError):
                f.valid_remote_dir(value)

    def test_ssh_never_disables_host_verification(self):
        with tempfile.TemporaryDirectory() as td:
            key = Path(td)/"test-key"
            hosts = Path(td)/"known_hosts"
            key.touch()
            hosts.touch()
            ssh = f.UsbSsh("fixture", 2222, "fixture-host", key, hosts)
            command = ssh.command("uname -m")
            self.assertIn("StrictHostKeyChecking=yes", command)
            self.assertIn("IdentitiesOnly=yes", command)
            self.assertIn("mobile@127.0.0.1", command)
            self.assertIn(str(key), command)


if __name__ == "__main__":
    unittest.main()
