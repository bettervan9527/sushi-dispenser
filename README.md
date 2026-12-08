# 🍣 cc牌回转寿司(3店) — 双 ZDT_X42S 自动分液系统

基于 **2 台张大头 ZDT_X42S 第二代闭环步进电机**（Emm5.0 Modbus-RTU 协议）的 10 孔转盘 + 润泽流体 42 蠕动泵桌面自动分液控制系统，提供 **Web 网页版（Vercel + Web Serial API）**、**Python 脚本 / Notebook**、**Windows 免安装 EXE 源码** 以及 **Three.js 3D 运行仿真**。

## 目录说明

- [`web/`](./web/)：纯静态网页控制台（支持 **精简版 / 全能版** 切换、Web Serial API 浏览器直连串口、离线模拟演示、内嵌 Three.js 3D 仿真），部署到 Vercel 时将 **Root Directory** 设为 `web` 即可，支持绑定 `*.vagano.cn` 自定义域名（详见 [`web/DEPLOY_VERCEL.md`](./web/DEPLOY_VERCEL.md)）。
- [`sushi/`](./sushi/)：Python 核心驱动、YAML 配置与桌面 GUI 源码：
  - `sushi/config/config.yaml`：RS485 串口、双电机导程/细分、10 孔坐标与泵标定参数；
  - `sushi/devices/sushi.py`：精简整合后的 `ZDTMotor` + `SushiDispenser` + 命令行入口；
  - `sushi/app/`：零依赖 Win32 串口桌面版源码（`motor_core.py`、`gui_lite.py`、`gui_pro.py`）；
  - `sushi/task.csv`：2~10 号样品瓶分液任务表（1 号孔为 5mL 棕色润洗液瓶）。
- [`1.0.ipynb`](./1.0.ipynb)：Jupyter Notebook 交互调试（蠕动泵单测 / 转盘独立演示 / 双电机联合分液）。
- [`cc牌回转寿司_双电机系统总览.html`](./cc牌回转寿司_双电机系统总览.html)：Three.js 真实 3D 运行仿真与 2D 接线原理图。
- [`cc牌回转寿司_离线3D版.html`](./cc牌回转寿司_离线3D版.html)：零外部依赖离线 Canvas 3D 备用版。

## 快速部署到 Vercel

1. 在 [vercel.com](https://vercel.com) 导入本仓库；
2. 将 **Root Directory** 设置为 `web`，其余构建命令留空；
3. 部署后在 **Settings → Domains** 绑定 `sushi.vagano.cn`（`CNAME -> cname.vercel-dns.com`），即可通过 HTTPS + Chrome/Edge 的 Web Serial API 直接操控双电机。
