<p align="center"><img src="assets/branding/banner.jpg" width="100%" alt="FreeWatch-Backport"></p>
<h1 align="center">FreeWatch-Backport</h1>
<p align="center">Give a first-generation cellular Apple Watch SE a second life on Free Mobile.</p>
<p align="center"><a href="README.md">English</a> · <a href="docs/README.fr.md">Français</a> · <a href="docs/README.zh-CN.md">简体中文</a></p>

## 5.3 preview

An independent, experimental compatibility guide and local toolkit. Not affiliated with Apple or Free. A genuine eligible Free subscription and normal operator authentication are required; this is not a free-service or activation-lock bypass.

| Reference hardware | Observed result |
|---|---|
| iPhone 7 (iPhone9,1), iOS 15.8.8, Free 50.0.1 | Temporary local compatibility profile, native CommCenter reload, normal carrier login |
| Apple Watch SE GPS + Cellular (Watch5,11), watchOS 10.6.2 | Original Free Watch 37.1 installed and independently read back |
| Combined procedure | Owner reported standalone cellular data and a successful call with Wi-Fi and Bluetooth disabled |

**Limits:** this is one hardware configuration, not general compatibility. A later diagnostic still found Free 37.1, but SIM/modem NotReady and no accessible ICCID. Sustained service, reboot persistence, incoming calls, emergency calls and all other models are not certified. The integrated 5.3 client has read-only hardware preflight evidence and simulated transaction tests, not a fresh end-to-end hardware activation. Do not rely on this setup for emergencies.

## Requirements

- The exact already-paired and USB-trusted iPhone/Watch combination above; active rootless jailbreak, working OpenSSH for the mobile user and legitimate interactive sudo on the iPhone. See [Dopamine](https://github.com/opa334/Dopamine) and [iOS CFW Guide](https://ios.cfw.guide/) for device-specific prerequisites. Pairing and jailbreaking are outside this kit.
- Your own normal Free account and subscription, and a Watch with no active or pending cellular plan. Do not remove a working plan to use this toolkit.
- Linux, Python 3, OpenSSH, usbmuxd, and the libimobiledevice tools `idevice_id` and `iproxy`. Install these from your distribution. Keep a backup and access to a working phone.
- One connected, unlocked iPhone, with the Watch nearby. This tool deliberately rejects other firmware/carrier profiles.

## Prepare

```sh
git clone https://github.com/GodsQuantum/FreeWatch-Backport.git
cd FreeWatch-Backport
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Set up existing key-based SSH access to the phone's mobile user. To enroll the USB host key, run `iproxy --local --source 127.0.0.1 2222:22` in one terminal. In another, connect with `ssh -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1` after independently verifying the phone's host-key fingerprint. If needed, use your existing local public key with `ssh-copy-id -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1`. Close the manual iproxy process before running the kit. Never disable host-key verification. Custom existing key/trust files can be selected with `--identity-file`, `--known-hosts-file`, `--host-key-alias` and `--ssh-port` before the subcommand.

```sh
.venv/bin/python freewatch.py status
.venv/bin/python freewatch.py check
```

The check is read-only on the devices. It downloads the two original archives directly from Apple over HTTPS, verifies pinned sizes and hashes, and rebuilds the exact qualified temporary profile from your phone's own stock overlay. No proprietary bundle or personal profile is distributed here.

## Apply (experimental)

Only proceed if the preflight passes, the Watch has no active or pending plan, and you accept unsupported compatibility and possible loss of cellular service.

```sh
.venv/bin/python freewatch.py apply --ack-unsupported --confirm-no-plan
```

The kit installs the original Watch bundle through the native iPhone installer and verifies the reported Watch version. It then stages a temporary iPhone profile with an exact stock backup, reloads CommCenter through interactive sudo, and waits while you complete the normal Free activation in the Watch app. Test ordinary mobile data and a normal call with Wi-Fi/Bluetooth briefly disabled, then restore both radios. Press Enter in the terminal to restore the stock iPhone profile; authenticate again if requested. Check the Watch again afterward. No reboot, erase, plan deletion or automatic retry is performed.

If restoration fails, keep the printed recovery directory. Once the earlier transaction has ended, use the same release and SSH options:

```sh
.venv/bin/python freewatch.py restore /var/mobile/Library/FreeWatchBackport.ABCDEF
```

Replace the example directory with your own printed path. Never post that path together with account identifiers or raw logs. Stop if the active overlay is unexpected or the Watch no longer reports the expected state. A successful local installation is not proof of provider registration or sustained service.

## Tests and provenance

```sh
PYTHONPATH=. python3 -B -m unittest discover -s tests
shellcheck reload_commcenter.sh
```

The original archives are pinned in the client: Free Watch 37.1 and iPhone 67.1, fetched from Apple's CDN. The method uses [pymobiledevice3](https://github.com/doronz88/pymobiledevice3) and [libimobiledevice](https://github.com/libimobiledevice/libimobiledevice). Check current [Free requirements](https://mobile.free.fr/option-montre-connectee) and [Apple cellular support](https://support.apple.com/fr-fr/119601). This release is outside the official compatibility matrix. The code and guide are MIT-licensed; Apple/Free materials remain their respective owners' property. No telemetry or account credentials are collected.
