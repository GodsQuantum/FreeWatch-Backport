<p align="center"><img src="../assets/branding/banner.jpg" width="100%" alt="FreeWatch-Backport"></p>
<h1 align="center">FreeWatch-Backport</h1>
<p align="center">Use your first-generation cellular Apple Watch SE on watchOS 10.6.2 with your Free Mobile subscription.</p>
<p align="center"><a href="../README.md">Français</a> · <a href="README.en.md">English</a> · <a href="README.zh-CN.md">简体中文</a></p>

## 5.3 — the method that worked for me

I got my first-generation cellular Apple Watch SE on watchOS 10.6.2 working with Free Mobile. With Wi-Fi and Bluetooth switched off, I could use mobile data, refresh the weather and make a call straight from the watch.

Version 5.3 brings together the two steps that worked for me: installing the Free carrier bundle on the Watch and reloading CommCenter on the iPhone to activate the plan. One tool, one procedure. Follow the steps in order.

## 1. Check your hardware

You need an iPhone 7 (iPhone9,1) on iOS 15.8.8 with Free carrier 50.0.1, a cellular SE 1 (Watch5,11) on watchOS 10.6.2, your own eligible Free plan/SIM/account, and a Linux computer with internet and a data USB cable. Other models, profiles and even other 10.6.x versions are not qualified. Do not update, erase or remove a working Watch plan to try this.

## 2. Prepare the iPhone and Watch

Back up both devices. Insert your Free SIM in the iPhone and verify calls/data and Settings > General > About (iOS 15.8.8, Free 50.0.1). Activate the appropriate rootless jailbreak using [iOS CFW Guide](https://ios.cfw.guide/) and [Dopamine](https://github.com/opa334/Dopamine). This kit does not jailbreak or repair pairing. In Sileo install OpenSSH Server, sudo and NewTerm 3 Beta if available. You need legitimate admin access and a known password. Use a non-default password. The Watch must already be paired, setup completed, and have no active/pending cellular plan. Try normal Apple pairing first if needed. Temporarily turning off iPhone Wi-Fi during one earlier setup step helped; turn it back on afterward. Fresh pairing on this exact firmware is not guaranteed. Stop if pairing fails. Keep the Watch unlocked and nearby.

## 3. Prepare the Linux computer

In a Linux terminal (all commands run there unless explicitly labeled):

Debian/Ubuntu:

```sh
sudo apt update
sudo apt install git python3 python3-venv openssh-client usbmuxd libimobiledevice-utils libusbmuxd-tools
```

Arch/CachyOS:

```sh
sudo pacman -S --needed git python python-pip openssh usbmuxd libimobiledevice libusbmuxd
```

```sh
command -v git python3 ssh idevice_id iproxy
iproxy --help
```

Expect five paths and iproxy supporting `LOCAL_PORT:DEVICE_PORT`, `--local`, `--source`. If necessary obtain a compatible [libusbmuxd](https://github.com/libimobiledevice/libusbmuxd).

```sh
git clone https://github.com/GodsQuantum/FreeWatch-Backport.git
cd FreeWatch-Backport
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python freewatch.py --version
```

Expect `5.3.0`. Keep this terminal in the kit directory.

## 4. Connect and trust the iPhone

Connect one unlocked iPhone, accept the trust prompt, and keep the cable attached until step 8 finishes.

```sh
idevice_id -l
idevicepair validate
```

Expect exactly one ID and successful validation. Never share the identifier. Check the data cable, trust and usbmuxd if missing. Accept legitimate trust prompts on the Watch during checks.

## 5. Set up SSH once

Reuse an existing trusted key if you have one. Otherwise, in the first Linux terminal create a dedicated key (do not overwrite one):

```sh
ssh-keygen -t ed25519 -f ~/.ssh/freewatch_ed25519
```

If passphrase protected, load it with `ssh-add ~/.ssh/freewatch_ed25519`. In a second Linux terminal start and leave running:

```sh
iproxy --local --source 127.0.0.1 2222:22
```

On the **iPhone**, open NewTerm and show the host fingerprint:

```sh
/var/jb/usr/bin/ssh-keygen -lf /var/jb/etc/ssh/ssh_host_ed25519_key.pub
```

Back in the first Linux terminal:

```sh
ssh -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1
```

Verify the matching fingerprint (or the corresponding key if another algorithm is negotiated), accept it, authenticate, then `exit` back to Linux. Never disable verification.

```sh
ssh-copy-id -i ~/.ssh/freewatch_ed25519.pub -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1
ssh -i ~/.ssh/freewatch_ed25519 -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1 'id -u'
```

Expect `501`. Sudo still requires legitimate authentication. Stop if SSH fails. Press Ctrl+C in the second terminal to stop iproxy before using the kit.

## 6. Check without installing anything

```sh
.venv/bin/python freewatch.py status
.venv/bin/python freewatch.py --identity-file ~/.ssh/freewatch_ed25519 check
```

Substitute your actual key path when reusing one. Optional SSH flags before the subcommand: `--known-hosts-file`, `--host-key-alias`, `--ssh-port`. Expect Watch OS `10.6.2`, iPhone Free `50.0.1` and `radio_readiness: ready`, Watch bundle `28.0` or `37.1`, and `stage: preflight`, `result: PASS`. The original archives are downloaded from Apple and hash checked. Stop on any error, mismatched state, missing trust or existing Watch ICCID. No Apple archive is distributed.

## 7. Install and activate

Only with no active or pending Watch plan and a passing check:

```sh
.venv/bin/python freewatch.py --identity-file ~/.ssh/freewatch_ed25519 apply --ack-unsupported --confirm-no-plan
```

1. Expect `watch_bundle` / `verified: true` if the original Watch package needed installing. Note the recovery directory. The kit stages the temporary phone profile.
2. Enter the phone admin password in the terminal when requested. CommCenter reloads; wait for `Open Watch > Cellular`.
3. **On the iPhone**, open Watch > My Watch > Cellular > Set Up Cellular and complete normal Free authentication in the carrier UI. No Free credentials in the terminal.
4. If activation fails, go to step 8 without deleting the plan or retrying. Respect provider refusal.
5. If activation works, leave the terminal open. Enable cellular on the Watch, briefly disable its Wi-Fi and Bluetooth in Settings, check connected status, refresh weather and make a normal call. Restore both radios.

## 8. Restore the iPhone and verify

In the Linux terminal press Enter even if activation failed, authenticate again if asked. Keep the cable attached. Expect `RESTORED`, then `local_activation_and_stock_restore` / `PASS` if local verification succeeds. That is not proof of network registration.

```sh
.venv/bin/python freewatch.py status
```

Expect Free `37.1`, ICCID present and Watch `radio_readiness: ready`. Repeat the brief standalone weather/call test after restoration. If a recovery folder is retained, keep it and, after the earlier transaction ends, use the same release and SSH options:

```sh
.venv/bin/python freewatch.py --identity-file ~/.ssh/freewatch_ed25519 restore /var/mobile/Library/FreeWatchBackport.ABCDEF
```

Replace the example path with the printed one. Stop on unexpected profiles, uncertain native results or failed restoration; no automatic retry. Never post raw logs or identifiers. Disconnect only after verification. If using Android, move the SIM back and independently test incoming/outgoing calls and data with the iPhone unavailable. This use and reboot persistence are not yet qualified. Some SMS/MMS and notifications require an online iPhone.

## Evidence

I verified installation of Free 37.1 and plan activation, then used standalone data and calls on my Watch. Version 5.3 combines that method and passes 36 tests and a read-only preflight on my hardware. I have not removed my working plan to repeat the whole 5.3 process. A later check showed NotReady and no accessible ICCID even though the carrier bundle remained installed. Persistence after CommCenter restoration and reboot is still to be verified. This is not an officially supported configuration; do not rely on it as your only means of calling emergency services. Independent project, not affiliated with Apple or Free. [MIT license](../LICENSE). [Free requirements](https://mobile.free.fr/option-montre-connectee) · [Apple](https://support.apple.com/fr-fr/119601) · [pymobiledevice3](https://github.com/doronz88/pymobiledevice3) · [libimobiledevice](https://github.com/libimobiledevice/libimobiledevice).
