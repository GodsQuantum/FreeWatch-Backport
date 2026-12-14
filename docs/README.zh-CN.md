<p align="center"><img src="../assets/branding/banner.jpg" width="100%" alt="FreeWatch-Backport"></p>
<h1 align="center">FreeWatch-Backport</h1>
<p align="center">在 watchOS 10.6.2 上使用第一代蜂窝版 Apple Watch SE 和法国 Free Mobile 套餐。</p>
<p align="center"><a href="../README.md">Français</a> · <a href="README.en.md">English</a> · <a href="README.zh-CN.md">简体中文</a></p>

## 5.3 — 我实际验证过的方法

我成功让自己的第一代蜂窝版 Apple Watch SE 在 watchOS 10.6.2 上使用 Free Mobile。关闭 Wi-Fi 和蓝牙后，我可以直接用手表上网、刷新天气并拨打电话。

5.3 版把我实际成功的两步合为一体：在手表上安装 Free 运营商配置，再重载 iPhone 的 CommCenter 来激活套餐。一个工具，一套流程。请按顺序完成以下步骤。

## 1. 检查硬件

需要 iPhone 7 (iPhone9,1)、iOS 15.8.8、Free 50.0.1；第一代蜂窝版 SE (Watch5,11)、watchOS 10.6.2；本人符合条件的 Free 套餐、SIM 卡及账户；有网络的 Linux 电脑和 USB 数据线。其他型号、配置及 10.6.x 的其他版本均未验证。不要为尝试此工具而升级、抹除设备或删除正常套餐。

## 2. 准备 iPhone 和手表

备份两台设备，将 Free SIM 插入 iPhone，确认通话、数据和设置 > 通用 > 关于本机中的版本。根据 [iOS CFW Guide](https://ios.cfw.guide/) 和 [Dopamine](https://github.com/opa334/Dopamine) 的适用说明启用 rootless 越狱。工具不会越狱或修复配对。在 Sileo 中安装 OpenSSH Server、sudo，以及可用的 NewTerm 3 Beta。需要合法的管理员权限和已知的非默认密码。手表必须已配对、设置完成、无正在激活或有效的蜂窝套餐。如果尚未配对，先使用 Apple 正常配对流程。此前一次设置临时关闭 iPhone Wi-Fi 后成功，请随后重新开启；不保证在此版本上重新配对成功。若失败请停止。保持手表解锁并靠近 iPhone。

## 3. 准备 Linux 电脑

打开终端。除特别注明外，所有命令均在 Linux 电脑上执行。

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

应显示五个路径，以及支持 `LOCAL_PORT:DEVICE_PORT`、`--local`、`--source` 的帮助。必要时安装兼容的 [libusbmuxd](https://github.com/libimobiledevice/libusbmuxd)。

```sh
git clone https://github.com/GodsQuantum/FreeWatch-Backport.git
cd FreeWatch-Backport
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python freewatch.py --version
```

应显示 `5.3.0`。保持此终端在工具目录中。

## 4. 连接并信任 iPhone

通过 USB 连接一台已解锁的 iPhone，接受信任提示，第 8 步结束前保持连接。

```sh
idevice_id -l
idevicepair validate
```

应只有一个设备标识且验证成功。不要分享标识。若未找到设备，检查数据线、信任和 usbmuxd。检查期间如手表出现正常信任提示，请确认。

## 5. 配置 SSH（一次即可）

已有可信 SSH 密钥时请复用。否则在第一个 Linux 终端生成专用密钥（不要覆盖已有文件）：

```sh
ssh-keygen -t ed25519 -f ~/.ssh/freewatch_ed25519
```

如设置了密钥口令，使用 `ssh-add ~/.ssh/freewatch_ed25519`。在第二个 Linux 终端运行并保持开启：

```sh
iproxy --local --source 127.0.0.1 2222:22
```

在 **iPhone** 的 NewTerm 中查看主机指纹：

```sh
/var/jb/usr/bin/ssh-keygen -lf /var/jb/etc/ssh/ssh_host_ed25519_key.pub
```

回到第一个 Linux 终端：

```sh
ssh -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1
```

确认指纹一致（协商其他算法时检查对应密钥），接受后登录，再输入 `exit` 返回 Linux。绝不要禁用主机密钥验证。

```sh
ssh-copy-id -i ~/.ssh/freewatch_ed25519.pub -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1
ssh -i ~/.ssh/freewatch_ed25519 -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1 'id -u'
```

应输出 `501`。sudo 仍需正常认证。失败时停止。在第二个终端按 Ctrl+C 结束 iproxy，工具会建立自己的临时 USB 转发。

## 6. 只读预检

```sh
.venv/bin/python freewatch.py status
.venv/bin/python freewatch.py --identity-file ~/.ssh/freewatch_ed25519 check
```

复用密钥时替换路径。可在子命令前指定 `--known-hosts-file`、`--host-key-alias`、`--ssh-port`。预期 Watch `10.6.2`，iPhone Free `50.0.1` 且 `radio_readiness: ready`，手表配置 `28.0` 或 `37.1`，预检 `stage: preflight`、`result: PASS`。工具从 Apple 下载原始归档并检查哈希，不分发 Apple 归档。遇到错误、版本不符、缺少信任或已有手表 ICCID，请停止。

## 7. 安装并激活

仅在预检通过且无有效或待激活套餐时继续：

```sh
.venv/bin/python freewatch.py --identity-file ~/.ssh/freewatch_ed25519 apply --ack-unsupported --confirm-no-plan
```

1. 如需要安装原始 Watch 配置，应出现 `watch_bundle` 和 `verified: true`。记下恢复目录，工具随后准备临时 iPhone 配置。
2. 在终端按提示输入 iPhone 管理员密码。CommCenter 重载后等待 `Open Watch > Cellular`。
3. **在 iPhone 上**，打开 Watch > 我的手表 > 蜂窝网络 > 设置蜂窝网络，完成正常的 Free 登录及激活。不要在终端输入 Free 凭据。
4. 激活失败时进入第 8 步，不要删除套餐或重试，尊重运营商拒绝。
5. 成功时保持终端开启。在手表设置中启用蜂窝数据，短暂关闭 Wi-Fi 和蓝牙，检查连接，刷新天气并拨打普通电话。随后重新开启两个无线功能。

## 8. 恢复 iPhone 并验证

回到 Linux 终端按 Enter，无论激活是否成功；必要时再次认证。恢复过程中不要拔线。应显示 `RESTORED`，本地验证成功时显示 `local_activation_and_stock_restore` 和 `PASS`，这不代表已注册网络。

```sh
.venv/bin/python freewatch.py status
```

预期 Free `37.1`、ICCID 存在、手表 `radio_readiness: ready`。恢复后重复短暂的独立天气及通话测试。若保留恢复目录，请等待前一事务结束并使用相同版本及 SSH 参数：

```sh
.venv/bin/python freewatch.py --identity-file ~/.ssh/freewatch_ed25519 restore /var/mobile/Library/FreeWatchBackport.ABCDEF
```

将示例路径替换为工具打印的路径。遇到异常配置、不确定的安装结果或恢复失败时停止，不自动重试。不要发布原始日志或标识。验证后拔线。若使用 Android，将 SIM 放回 Android，独立测试 iPhone 不可用时的来电、去电和数据。此用途及重启保持尚未验证，部分短信和通知需要 iPhone 在线。

## 实际证据

我验证了 Free 37.1 的安装、套餐激活，以及手表独立上网和通话。5.3 整合了这一方法，通过 36 项测试及真实设备只读预检。我没有删除已经可用的套餐来重新执行完整的 5.3 流程。后续一次检测显示配置仍在，但基带 NotReady 且 ICCID 不可读取。恢复 CommCenter 和重启后的持续稳定性仍待验证。本方案不受官方支持，请勿将其作为拨打紧急电话的唯一方式。独立项目，与 Apple 或 Free 无关联。[MIT 许可](../LICENSE) · [Free 要求](https://mobile.free.fr/option-montre-connectee) · [Apple](https://support.apple.com/fr-fr/119601) · [pymobiledevice3](https://github.com/doronz88/pymobiledevice3) · [libimobiledevice](https://github.com/libimobiledevice/libimobiledevice)。
