# Omarchy Cast

Play audio from one Linux computer through another on the same LAN using PipeWire.<br>
通过 PipeWire，把一台 Linux 电脑的声音投送到局域网内的另一台电脑。

## Quick start · 快速开始

**1. Install on both computers · 两台电脑都安装**

Requires Linux, systemd, PipeWire with `pipewire-pulse`, `pactl`, Avahi, Python 3 and PyGObject. The desktop app uses GTK 4. Start `avahi-daemon` on both hosts.<br>
两台电脑都需要上述依赖。请确保 `avahi-daemon` 已启动，以便自动发现设备。

```bash
git clone https://github.com/yangkang5303/omarchy-cast.git
cd omarchy-cast
./install.sh
```

**2. On the receiver · 在播放声音的电脑上**

Enable receiving at login and allow the **sender’s IPv4 address**. Replace the example IP below.<br>
启用接收和登录自启。把示例 IP 换成**发送端的局域网 IPv4 地址**。

```bash
omarchy-cast enable-receiver
omarchy-cast allow add 192.168.1.10
```

> Only allow trusted devices. Access is based on source IP, and allowed devices can control the audio server.<br>
> 默认拒绝所有连接。接收端仅按来源 IP 授权，获准的设备可以控制音频服务器，请只添加可信设备。

**3. On the sender · 在发送声音的电脑上**

Find the receiver, then replace `studio` with its name from the list.<br>
先查找接收端，再把 `studio` 换成列表中的设备名。

```bash
omarchy-cast list
omarchy-cast connect studio
```

By default, Cast moves current playback and becomes the default output. Run `omarchy-cast disconnect --all` to stop casting.<br>
默认会转移当前播放并切换系统输出。运行 `omarchy-cast disconnect --all` 停止投送。

## Desktop & bar · 桌面与顶部栏

Run `omarchy-cast gui` to manage devices, settings and network diagnostics. The optional Omarchy bar plugin opens the panel on left-click and the GTK window on right-click.<br>
运行 `omarchy-cast gui` 管理设备、设置和网络诊断。可选装以下顶部栏插件，左键打开面板，右键打开 GTK 窗口。

```bash
omarchy plugin add https://github.com/yangkang5303/omarchy-cast.git --enable
```

Both interfaces follow Omarchy’s display language and support English and Chinese.<br>
两个界面都跟随 Omarchy 显示语言，支持中文和英文。未设置 Omarchy 语言时，GTK 使用系统语言。

## Troubleshooting · 排障

| Symptom · 现象 | Check · 检查 |
| --- | --- |
| No devices · 找不到设备 | Check Avahi and multicast UDP 5353 on both hosts. 检查两端的 Avahi 服务和 UDP 5353 组播。 |
| Cannot connect · 连接失败 | Check `omarchy-cast allow list` on the receiver and TCP 4713. 核对接收端允许列表和防火墙，仅向可信发送端开放 TCP 4713。 |
| Wrong address · 地址错误 | Bind to the receiver’s own stable IPv4 with `omarchy-cast config --set listen 192.168.1.20`. 将示例地址替换为接收端自己的固定 IPv4。 |
| No sound · 没有声音 | Run `omarchy-cast diagnostics` on both hosts. 在两端运行诊断，并检查输出设备和音量。 |

## Maintenance · 维护

| Task · 操作 | Command · 命令 |
| --- | --- |
| Status · 查看状态 | `omarchy-cast status` |
| Stop receiving and disable autostart · 停止接收并取消自启 | `omarchy-cast disable-receiver` |
| Update from the repo · 在源码目录更新 | `git pull --ff-only && ./install.sh` |
| Run tests · 运行测试 | `python3 -m unittest discover -s tests` |
| Uninstall · 卸载程序 | `omarchy-cast uninstall` |
| Remove bar plugin · 移除顶部栏插件 | `omarchy plugin remove yangkang5303.audio-cast` |

Updating restarts an active receiver. Update the bar plugin separately if installed.<br>
升级会重启正在运行的接收服务。已安装的顶部栏插件需单独更新。
