"""Simulate the device-side transaction with fake admin/service tools."""
import hashlib
import os
from pathlib import Path
import pty
import re
import subprocess
import tempfile
import unittest

import phone_profile as profile

SCRIPT = Path(__file__).resolve().parents[1].joinpath("reload_commcenter.sh").read_text()


class TransactionTests(unittest.TestCase):
    def run_case(self, mode, recover=False):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bin_dir = root/"bin"
            bin_dir.mkdir()
            data = root/"FreeWatchBackport.ABCDEF"
            data.mkdir()
            cache = root/"overlay"
            lock = root/"lock"
            old, new = b"original fixture", b"candidate fixture"
            cache.write_bytes(old)
            (data/"original.plist").write_bytes(old)
            (data/"candidate.plist").write_bytes(new)
            for name, value in (("pid","582"),("auth","0"),("calls","")):
                (root/name).write_text(value)
            script = SCRIPT
            substitutions = {
                "PATH=/var/jb/usr/bin:/var/jb/usr/sbin:/var/jb/bin:/var/jb/sbin:/usr/bin:/usr/sbin:/bin:/sbin":
                    f"PATH={bin_dir}:/usr/bin:/bin",
                profile.OVERLAY: str(cache),
                "LOCK=/var/mobile/Library/FreeWatchBackport.lock": f"LOCK={lock}",
                "^/var/mobile/Library/FreeWatchBackport\\.[A-Za-z0-9]{6,32}$":
                    "^" + re.escape(str(data)) + "$",
                profile.BASE_SHA: hashlib.sha256(old).hexdigest(),
                profile.CANDIDATE_SHA: hashlib.sha256(new).hexdigest(),
                "/var/jb/usr/bin/launchctl": str(bin_dir/"launchctl"),
                "/var/jb/usr/bin/sudo": str(bin_dir/"sudo"),
            }
            for a, b in substitutions.items():
                self.assertIn(a, script)
                script = script.replace(a, b)
            def executable(name, text):
                p=bin_dir/name
                p.write_text("#!/bin/sh\nset -eu\n"+text+"\n")
                p.chmod(0o700)
            executable("id", 'printf "501\\n"')
            executable("stat", 'printf "644 mobile:mobile\\n"')
            executable("sudo", """
case "$1" in
-v)
    n=$(cat "$FIXTURE/auth")
    n=$((n+1)); printf '%s' "$n" > "$FIXTURE/auth"
    if [ "$MODE" = initial_auth_failure ]; then exit 1; fi
    if [ "$MODE" = restore_auth_failure ] && [ "$n" = 2 ]; then exit 1; fi
    exit 0 ;;
-n) shift ;;
esac
if [ "$1" = -l ]; then exit 0; fi
if [ "$MODE" = expired ] && [ "$(wc -l < "$FIXTURE/calls")" -ge 1 ] &&
   [ "$(cat "$FIXTURE/auth")" -lt 2 ]; then exit 1; fi
exec "$@"
""")
            executable("launchctl", """
case "$1" in
print) printf "pid = %s\\n" "$(cat "$FIXTURE/pid")" ;;
kickstart)
    printf 'reload\\n' >> "$FIXTURE/calls"
    n=$(wc -l < "$FIXTURE/calls")
    if [ "$MODE" = first_reload_failure ] && [ "$n" = 1 ]; then exit 1; fi
    if [ "$MODE" = restore_reload_failure ] && [ "$n" = 2 ]; then exit 1; fi
    p=$(cat "$FIXTURE/pid"); printf '%s' "$((p+1))" > "$FIXTURE/pid"
    if [ "$MODE" = regenerated ] && [ "$n" = 1 ]; then
        cp "$FIXTURE/FreeWatchBackport.ABCDEF/original.plist" "$FIXTURE/overlay"
    fi
    if [ "$MODE" = unexpected ] && [ "$n" = 1 ]; then
        printf 'unexpected' > "$FIXTURE/overlay"
    fi ;;
*) exit 1 ;;
esac
""")
            target=data/"reload_commcenter.sh"
            target.write_text(script)
            env=dict(os.environ, MODE=mode, FIXTURE=str(root))
            def execute(action, current_env):
                master, slave=pty.openpty()
                try:
                    proc=subprocess.Popen(["/bin/sh",str(target),action],env=current_env,
                                          stdin=slave,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
                    os.write(master,b"\n")
                    out=proc.communicate(timeout=20)[0].decode()
                    return proc.returncode,out
                finally:
                    os.close(master); os.close(slave)
            rc,out=execute("apply",env)
            retained=lock.exists()
            self.assertEqual((data/"original.plist").read_bytes(),old,out)
            if mode != "unexpected":
                self.assertEqual(cache.read_bytes(),old,out)
            else:
                self.assertEqual(cache.read_bytes(),b"unexpected",out)
            if recover:
                self.assertTrue(retained,out)
                recovery_rc,recovery_out=execute("restore",dict(env,MODE="success"))
                self.assertEqual(recovery_rc,0,recovery_out)
                self.assertIn("RESTORED",recovery_out)
                self.assertFalse(lock.exists(),recovery_out)
            self.assertEqual(list(root.glob(".freewatch-reload.*")),[])
            return rc,out,retained,int((root/"auth").read_text()),len((root/"calls").read_text().splitlines())

    def test_success_and_fresh_auth(self):
        rc,out,lock,auth,calls=self.run_case("success")
        self.assertEqual((rc,lock,auth,calls),(0,False,2,2),out)

    def test_expired_sudo_is_refreshed(self):
        rc,out,lock,auth,calls=self.run_case("expired")
        self.assertEqual((rc,lock,auth,calls),(0,False,2,2),out)

    def test_initial_auth_failure_no_write_or_reload(self):
        rc,out,lock,auth,calls=self.run_case("initial_auth_failure")
        self.assertNotEqual(rc,0,out)
        self.assertEqual((lock,calls),(False,0),out)

    def test_final_auth_failure_and_explicit_recovery(self):
        rc,out,lock,_,_=self.run_case("restore_auth_failure",recover=True)
        self.assertNotEqual(rc,0,out)
        self.assertTrue(lock,out)

    def test_restore_reload_failure_recoverable(self):
        rc,out,lock,_,_=self.run_case("restore_reload_failure",recover=True)
        self.assertNotEqual(rc,0,out)
        self.assertTrue(lock,out)

    def test_first_reload_failure_restores_original(self):
        rc,out,lock,_,calls=self.run_case("first_reload_failure")
        self.assertNotEqual(rc,0,out)
        self.assertEqual((lock,calls),(False,2),out)

    def test_system_regeneration_stops(self):
        rc,out,lock,_,calls=self.run_case("regenerated")
        self.assertEqual((rc,lock,calls),(2,False,2),out)

    def test_unexpected_cache_is_not_overwritten(self):
        rc,out,lock,_,calls=self.run_case("unexpected")
        self.assertNotEqual(rc,0,out)
        self.assertEqual((lock,calls),(True,1),out)


if __name__ == "__main__":
    unittest.main()
