# 环序滴注台(回转寿司) 双电机自动分液系统

基于 **2 台张大头 ZDT_X42S 第二代闭环步进电机**（Emm5.0 Modbus-RTU 协议）的 10 孔转盘 + 蠕动泵自动分液控制系统。所有核心代码已精简整合为 4 个文件，开箱即用。

## 1. 硬件拓扑

共用 **1 个 USB 转 RS485（数之路 LX08A/LX08H，默认 `COM10` / `115200`）** 和 **1 个 T 型 2 进 4 出快接电源分线端子（24V）**：

| 设备 | Modbus ID | 机械结构 | 导程 `lead` | 换算 |
| :--- | :---: | :--- | :---: | :--- |
| `pump`（蠕动泵） | `1` | ZDT_X42S + 润泽流体 42 蠕动泵头 + 硅胶管 + 500mL 大烧杯 | `360°` | 1 圈 = `3200` 脉冲 = `360°` |
| `turntable`（10 孔转盘） | `2` | ZDT_X42S + DLE42 `10:1` 减速机 + 双层 10 孔转盘（1 号润洗瓶 + 2~10 号 3mL 样品瓶） | `36°` | 电机 1 圈 = 转盘 `36°` = 1 个孔位 |

## 2. 项目结构

```text
sushi/
├── config/
│   └── config.yaml          # 统一配置 (串口、双电机参数、10孔布局、泵标定)
├── devices/
│   ├── __init__.py
│   └── sushi.py             # 核心驱动 ZDTMotor + 总控 SushiDispenser + 命令行入口
├── task.csv                 # 2~10 号样品孔分液任务表 (well,volume_ml,wait_sec)
└── README.md                # 本说明文档
```
根目录附统一调试 Notebook：[../1.0.ipynb](../1.0.ipynb)（模块 A 蠕动泵 / 模块 B 转盘 / 模块 C 联动）与 3D/2D 接线页 [../环序滴注台(回转寿司)_双电机系统总览.html](../环序滴注台(回转寿司)_双电机系统总览.html)。

## 3. 安装依赖

```bash
pip install pymodbus pyserial pyyaml
```

## 4. 快速使用

### 方式一：Jupyter Notebook（推荐调试）
打开根目录 [1.0.ipynb](../1.0.ipynb)，将 `run_steps = True` 后按需运行对应模块：
- **模块 A**：单独测试 1 号蠕动泵（正反转、预充、称重标定 `revs_per_ml`）
- **模块 B**：独立展示 2 号 10 孔转盘（回零 → 1 号润洗孔停 `5s` → 2~10 号逐孔停 `4s` → 回 1 号孔）
- **模块 C**：双电机联合执行 `sushi/task.csv` 自动分液

### 方式二：命令行运行 (`devices/sushi.py`)
```bash
# 干跑预览 (不连电机)
python sushi/devices/sushi.py --dry-run
python sushi/devices/sushi.py --demo-turntable --dry-run

# 仅展示 10 孔转盘流程 (不联动蠕动泵)
python sushi/devices/sushi.py --demo-turntable

# 双电机联合分液 (先在 1 号润洗孔预充，再逐孔注液，Ctrl+C 自动急停)
python sushi/devices/sushi.py --preflush
```
