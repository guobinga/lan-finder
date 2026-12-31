<div align="center">
  <img src="src/assets/icon_master.png" width="96" height="96" alt="内网寻踪 Logo" />
  <h1>内网寻踪 · LAN Finder</h1>
  <p><b>不必记住任何一个 IP 地址 — 常驻 Windows 系统托盘的一站式局域网设备管理器</b></p>
  <p>自动发现 NAS、电脑、路由器与智能家居，IP、备注、分类和自定义端口自动本地保存，打开即是设备清单，免背 IP、免重扫，一键直达管理页或远程桌面。无需账号、无需服务器、数据不出本地。</p>
  <p>
    <a href="https://github.com/guobinga/lan-finder/actions/workflows/ci.yml"><img src="https://github.com/guobinga/lan-finder/actions/workflows/ci.yml/badge.svg" alt="CI Status" /></a>
    <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0ea5e9?style=flat-square" alt="Windows 10/11" />
    <img src="https://img.shields.io/badge/Python-3.11%2B-2563eb?style=flat-square" alt="Python 3.11+" />
    <img src="https://img.shields.io/badge/Version-1.5.0-00a884?style=flat-square" alt="Version 1.5.0" />
    <img src="https://img.shields.io/badge/License-MIT-475569?style=flat-square" alt="MIT License" />
  </p>
</div>

<p align="center">
  <img src="docs/preview-main.png" alt="内网寻踪主界面预览" width="100%" />
</p>

---

## 💡 为什么做这个

我的工位上摆着好几台电脑，专门用来跑模拟和运算。它们大多不接显示器，显卡上插着欺骗器（显卡诱骗器），平时就靠远程连进去看进度、调参数。

市面上的远程软件我试过不少，实在用不顺手：要注册账号、要登录、弹窗广告、免费版还限速限画质，明明机器就在我旁边几米远，画面却要绕公网服务器转一圈。其实在同一个局域网里，Windows 自带的远程桌面（RDP）又快又稳，画质和延迟都好得多——唯一的麻烦是，我得记住每台机器的 IP，而 IP 还会变。

于是就有了「内网寻踪」：它会自动扫描局域网，把所有设备找出来排成一个列表。跑运算的电脑双击就直达远程桌面；顺手把工位上的路由器、飞牛 NAS 也一并接了进来，点一下就打开管理页。不用记 IP，不用装一堆远程软件，不用注册任何账号，数据也不出本地。

如果你也有几台无头主机、NAS、软路由之类的设备天天要连，希望它也能帮你省点事。

---

## ✨ 核心特性

- **清透机能风桌面界面**：采用清透浅蓝白 + 深海机能侧栏设计，配备 3x 超采样抗锯齿几何切角控件、右侧实时设备检视面板（含彩色服务端口标签云）、侧栏全息雷达 HUD，支持 Windows 10/11 多显示器 **100%–200% Per-Monitor V2 DPI 自适应**。
- **多协议局域网发现**：融合 Windows 原生 ICMP Ping、常用服务 TCP 端口探测、mDNS、SSDP 与 ARP 邻居解析，支持禁 Ping 主机识别、弱信号「耐心模式」和自定义多网段/扩展网段查找。
- **家庭 NAS / 远程电脑 / 智能家居深度适配**：
  - 自动识别 **飞牛 fnOS**（5666/5667、8000/8001）、群晖、威联通等 NAS 及路由器管理页，一键浏览器直达；
  - 电脑条目直接调用系统 `mstsc.exe /v:IP` 启动 Windows 远程桌面，**完全沿用系统已保存凭据**；
  - 内置 **智能家居 / IoT** 分类（智能插座、网关、传感器等无管理页设备仅做在线与延迟监测）及纯本地常见 **MAC OUI 厂商识别**。
- **一键「探测全部」与单机即时探测**：除全网段扫描外，支持仅对列表内已保存设备并发探测在线状态与延迟（数秒完成），并完整兼容**中继路由器代理 ARP**，绝不因代理 MAC 覆盖已设置的备注与分类。
- **系统托盘静默常驻**：首次运行弹窗询问是否开启开机静默启动（默认“否”），随时可在托盘右键开关；支持最小化/关闭收至托盘、单实例唤醒，本地配置采用原子写入持久化并防损坏覆盖。
- **隐私克制、绿色便携**：不读取或保存任何密码、不扫描公网、不改动路由器与防火墙配置；支持打包为单个 ~15MB 绿色 EXE，无需目标机器安装 Python。

---

## 🚀 快速开始

### 方式一：直接下载绿色版（推荐）
前往本仓库右侧 **[Releases](../../releases)** 页面下载最新的 `lan-finder_v1.5.0_win64.exe`，双击即可运行，无需安装任何运行环境。

> **关于杀软提示**：由于单文件版由 PyInstaller 打包且未购买商业代码签名证书，Windows Defender 或部分安全软件偶尔可能出现误报。本项目代码全部开源，你也可以直接通过下方源码方式自行运行或编译。

### 方式二：从源码运行
需要 Windows 10 / 11 及 Python 3.11+（推荐 Python 3.13）：

```powershell
# 1. 仅安装运行依赖（pillow + pywin32）
pip install -r requirements.txt

# 2. 直接启动桌面端
python src/lan_launcher.py
```

### 方式三：自行运行测试并打包 EXE

```powershell
# 1. 安装打包依赖（含 PyInstaller）
pip install -r requirements-dev.txt

# 2. 一键运行全部 51 项单元测试、打包单文件 EXE、生成 SHA256 并执行成品冒烟校验
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

打包完成后成品及校验文件位于 `release/内网寻踪_v1.5.0_win64.exe` 与 `release/SHA256SUMS.txt`。

---

## 🧭 使用说明

| 操作 | 说明 |
| --- | --- |
| **开始查找** | 点击右上角按钮扫描当前网卡子网；点击「查找设置 ▾」可切换网卡、输入多网段（逗号分隔）、启用「扩展查找」或「耐心模式」 |
| **探测全部 / 单机探测** | 点击工具栏「探测全部」快速并行刷新列表内所有设备的在线状态与延迟；在右侧检视面板或右键菜单可单独探测某台设备 |
| **手动添加 / 编辑** | 无需先扫描即可直接录入内网 IP、分类、备注名称和自定义 HTTP/HTTPS 管理端口 |
| **一键连接** | 双击设备行、点击行末按钮或右侧面板主按钮即可打开网页管理或 Windows 远程桌面；点击侧栏底部 `GW` 地址可直接打开当前网关管理页 |
| **右键菜单** | 快速连接、单机探测、编辑、查看详情、复制 IP / MAC、其他连接方式、删除单台设备 |
| **中继路由说明** | 桥接 / AP 模式可直接同网段扫描；WISP / 二级 NAT 路由模式建议连接下级路由器 Wi-Fi 或 LAN 口后刷新网卡重扫 |

---

## 🔒 隐私与安全边界

- 仅扫描 IPv4 私有网段（`10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`），拒绝公网地址。
- 网页标题识别仅请求根路径，最多读取 24 KiB，不跟随重定向、不使用系统代理、不发送认证信息。
- 远程桌面仅读取当前用户 `mstsc` 目标主机名列表用于设备类型提示，**不读取也不存储任何用户名或密码**。
- 所有设备记录仅保存在程序同级 `data/devices.json`，不上传任何遥测或外部请求。

---

## 📂 项目结构

```text
.
├── src/
│   ├── lan_launcher.py      # 单实例锁、开机静默启动与托盘引导
│   ├── lan_finder.py        # 主应用生命周期、扫描调度与并行探测
│   ├── lan_engine.py        # ICMP / TCP / mDNS / SSDP / ARP 探测引擎
│   ├── lan_layout.py        # 清透机能风双栏工作台布局
│   ├── lan_widgets.py       # 3x 抗锯齿切角控件、全息雷达 HUD 与 DWM 标题栏
│   ├── lan_display.py       # 多显示器 Per-Monitor DPI 与响应式适配
│   ├── lan_actions.py       # 列表渲染、右侧实时检视面板与连接操作
│   ├── lan_saved_ui.py      # 手动添加/编辑/删除与右键菜单
│   ├── lan_inventory.py     # 本地 JSON 原子存储、共享 MAC 保护与 OUI 厂商识别
│   ├── lan_connections.py   # 系统远程桌面调用与目标读取
│   ├── lan_tray.py          # Windows 原生系统托盘集成
│   └── assets/              # 应用图标、生成脚本、Manifest 与版本元数据
├── tests/                   # 51 项自动化单元测试（引擎/连接/DPI/托盘/持久化）
├── .github/workflows/ci.yml # GitHub Actions Windows 自动化测试工作流
├── docs/                    # README 展示截图
├── build.ps1                # 一键测试 + PyInstaller 打包 + SHA256 + 成品冒烟校验
├── CHANGELOG.md             # 版本更新日志
├── requirements.txt         # 运行依赖（pillow, pywin32）
├── requirements-dev.txt     # 开发/打包依赖（含 pyinstaller）
└── LICENSE                  # MIT License
```

---

## 📄 开源协议

本项目基于 [MIT License](LICENSE) 开源。
