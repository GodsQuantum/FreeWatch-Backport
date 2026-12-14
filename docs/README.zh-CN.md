<p align="center"><img src="../assets/branding/banner.jpg" width="100%" alt="FreeWatch-Backport"></p>
<h1 align="center">FreeWatch-Backport</h1>
<p align="center">让第一代蜂窝版 Apple Watch SE 在法国 Free Mobile 网络上继续使用。</p>
<p align="center"><a href="../README.md">English</a> · <a href="README.fr.md">Français</a> · <a href="README.zh-CN.md">简体中文</a></p>

## 5.3 实验预览

独立的本地兼容性工具和指南，与 Apple 或 Free 无关联。需要合法的 Free 订阅及正常运营商认证。本工具不提供免费服务，也不绕过激活锁。

| 参考设备 | 实际观察 |
|---|---|
| iPhone 7 (iPhone9,1)、iOS 15.8.8、Free 50.0.1 | 临时本地配置、原生 CommCenter 重载、正常 Free 登录 |
| Apple Watch SE GPS + Cellular (Watch5,11)、watchOS 10.6.2 | 安装原始 Free Watch 37.1 并独立读回 |
| 组合流程 | 用户报告关闭 Wi-Fi 和蓝牙后可独立使用蜂窝数据和拨打电话 |

**限制：** 仅验证过一套硬件组合。后续诊断仍显示 Free 37.1，但 SIM/基带 NotReady，ICCID 不可读取。持续服务、重启后保持、来电、紧急呼叫及其他型号尚未验证。集成版 5.3 已通过真实设备只读预检和模拟事务测试，尚未重新在真实设备上完成整套激活。请勿依赖此配置处理紧急情况。

## 前提条件

- 上述已配对且 USB 已信任的精确 iPhone/Watch 组合；iPhone 已启用 rootless 越狱、mobile 用户的 OpenSSH 和合法交互式 sudo。参考 [Dopamine](https://github.com/opa334/Dopamine) 和 [iOS CFW Guide](https://ios.cfw.guide/)。本工具不负责越狱或配对。
- 自己的正常 Free 账号及订阅，手表没有已激活或正在激活的蜂窝套餐。不要为了试用而删除正常工作的套餐。
- Linux、Python 3、OpenSSH、usbmuxd，以及 libimobiledevice 的 `idevice_id` 和 `iproxy`。通过发行版安装。保留备份及可正常使用的手机。
- 仅连接一台已解锁 iPhone，手表保持在附近。其他固件或运营商配置将被拒绝。

## 准备

```sh
git clone https://github.com/GodsQuantum/FreeWatch-Backport.git
cd FreeWatch-Backport
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

准备 mobile 用户的 SSH 密钥认证。一个终端运行 `iproxy --local --source 127.0.0.1 2222:22`。独立核对 iPhone SSH 主机密钥指纹后，在另一终端运行 `ssh -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1`。如需授权已有公钥，使用 `ssh-copy-id -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1`。运行工具前关闭手动启动的 iproxy。不要禁用主机密钥验证。自定义 `--identity-file`、`--known-hosts-file`、`--host-key-alias`、`--ssh-port` 参数应位于子命令前。

```sh
.venv/bin/python freewatch.py status
.venv/bin/python freewatch.py check
```

预检对设备只读。工具通过 HTTPS 从 Apple 下载两份原始归档，核对固定大小及哈希，并从本机 iPhone 原始配置重建经过验证的临时配置。仓库不分发专有归档或个人配置。

## 实验性应用

仅在预检通过、手表无已激活或待激活套餐、且接受不受官方支持及可能失去蜂窝服务的风险时继续。

```sh
.venv/bin/python freewatch.py apply --ack-unsupported --confirm-no-plan
```

工具通过 iPhone 原生安装服务安装原始 Watch 归档并读取版本。随后备份 iPhone 原始配置，加载临时配置，并通过交互式 sudo 重载 CommCenter。请在 Watch 应用中完成正常 Free 登录及激活。短暂关闭 Wi-Fi 和蓝牙，测试蜂窝数据及普通电话，然后重新开启这两项无线功能。在终端按 Enter 恢复 iPhone 原始配置，必要时再次认证。恢复后检查手表服务。工具不会自动重启整机、抹除设备、删除套餐或重试。

若恢复失败，保留显示的恢复目录。前一次事务结束后，使用相同版本及 SSH 参数：

```sh
.venv/bin/python freewatch.py restore /var/mobile/Library/FreeWatchBackport.ABCDEF
```

将示例路径替换为实际显示的目录。不要发布账户标识或原始日志。如活动配置或手表状态异常，停止操作。本地安装成功不等于已注册网络或持续服务。

## 测试与来源

```sh
PYTHONPATH=. python3 -B -m unittest discover -s tests
shellcheck reload_commcenter.sh
```

固定版本的原始 Free Watch 37.1 和 iPhone 67.1 归档从 Apple CDN 下载。工具使用 [pymobiledevice3](https://github.com/doronz88/pymobiledevice3) 和 [libimobiledevice](https://github.com/libimobiledevice/libimobiledevice)。参考 [Free 要求](https://mobile.free.fr/option-montre-connectee) 和 [Apple 兼容性](https://support.apple.com/fr-fr/119601)。此配置不受官方支持。代码和指南采用 MIT 许可证；Apple/Free 材料归相应权利人所有。不收集遥测或账号凭据。
