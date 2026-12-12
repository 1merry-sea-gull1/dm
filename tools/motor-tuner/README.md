# DM Motor Tuner

DM-MC02 六电机调试上位机第一版。

当前阶段是 **PC 端界面 + 协议层 + USB CDC 桥接固件 + MCU 参数持久化 + 编译/烧录工具 + 模拟器**。桥接固件已经能通过 `COM` 口转发 CAN，并完成 PING、CAN 反馈和 MCU 参数读写联调。

## 启动软件

双击：

```text
tools/motor-tuner/run.bat
```

首次运行会：

1. 在 `.venv` 创建 Python 虚拟环境。
2. 安装 `PySide6` 和 `pyocd`。
3. 启动桌面程序。

也可以手动运行：

```powershell
cd tools/motor-tuner
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```

## 当前可用功能

- 模拟器模式，不需要硬件
- 串口/USB CDC 连接入口
- 六电机实时反馈表
- MIT、位置速度、速度控制页
- 速度页使用 MIT 速度阻尼（Kp=0、Kd>0），不要求切换电机内部 CTRL_MODE
- 使能、失能、设置零点
- 六路原始 CAN 帧发送
- MCU 六电机角色、启用、总线、ID、方向、扭矩限幅编辑
- 从 MCU 读取参数、写入 MCU 内存、保存到 MCU 内部 Flash、恢复默认
- 通过 ST-Link/SWD 直接读取和写入 MCU Flash 参数（无需 MCU USB 串口）
- 参数保存到 `config.json`
- 独立的“编译固件”和“烧录固件”按钮
- 独立的 `build_bridge.bat` 和 `flash_bridge.bat`
- 通信日志

模拟器下可以先确认界面和操作流程：

1. 链路选择“模拟器”。
2. 点击“连接”。
3. 选择电机。
4. 点击“使能”。
5. 在 MIT 页设置 Kp、目标位置，勾选周期发送。
6. 观察右侧反馈表。

模拟器不会连接真实电机。

## 与真实硬件连接

真实链路：

```text
PC
 │ USB CDC 虚拟串口
DM-MC02 桥接固件
 │ FDCAN1 / FDCAN2, 1 Mbps
DM4310 电机
```

桥接固件工程：

```text
dm-mc02-master/例程/CtrBoard-H7_USB/MDK-ARM/CtrBoard-H7_USB.uvprojx
```

已经实现：

- USB CDC 虚拟串口，Windows 识别为 `USB 串行设备 (COMx)`
- `protocol.py` 中的帧格式和 CRC16
- `PING` / `ACK`
- `CAN_TX` / `CAN_RX`，CAN1/CAN2 各 1 Mbps
- CAN 事件流开关 `CAN_STREAM_START` / `CAN_STREAM_STOP`
- MCU 参数 `GET/SET/SAVE/RESET`
- MCU 参数保存到内部 Flash 最后一个 128 KB 扇区
- 已验证通过 `COM7` 收到 4 号电机 `0x14` 的 8 字节反馈

尚未实现：

- 电机寄存器参数页面 `MOTOR_PARAM_READ/WRITE`
- 正式轮腿固件启动时读取这套参数
- 参数版本迁移和双备份

桥接固件是独立的调试固件，不会自动使能或转动电机。真实控制仍由上位机发出的 CAN 帧决定。

## MCU 参数

MCU 参数区地址：

```text
0x080E0000，最后一个 128 KB 扇区
```

记录包含版本、80 字节参数和 CRC32。每个电机包含：

```text
总线 | 控制 ID | 反馈 ID | 启用 | 方向 | 扭矩限幅
```

操作语义：

- “写入 MCU 内存”：只更新 RAM，立即生效，但掉电丢失。
- “保存到 MCU Flash”：把当前 RAM 参数写入内部 Flash。
- “恢复默认”：恢复默认参数，仍需点击保存才会掉电保持。
- 重新编译并烧录桥接固件时，烧录脚本使用扇区擦除，不会主动清除最后一个参数扇区。

### 只用 ST-Link 修改参数

MCU 参数页下方还有：

```text
ST-Link 读取
ST-Link 写入并保存
```

它们通过 `swd_config.py` 和 PyOCD 直接访问 `0x080E0000`，不要求 MCU USB CDC 串口。此时只需要 ST-Link：

- 读取会短暂暂停 MCU 内核，然后恢复运行。
- 写入会擦除参数扇区、写入参数并复位 MCU，确保新参数生效。
- 如果目标 Flash 中没有有效参数，读取会显示默认值，之后可以写入。
- 同一时间不能和“烧录固件”同时执行。
- 部分 ST-Link 克隆无法读取 USB 字符串序列号，工具会自动使用兼容回退，不需要安装额外驱动。

固件烧录也走同一个 ST-Link 通道：`flash_bridge.bat` 调用 `swd_config.py flash`，使用 PyOCD 的 Flash 算法烧录 `.hex` 并复位。若首次擦除超时，批处理会启动新的 Python 进程自动重试一次。

注意：当前这 80 字节参数由桥接固件保存和回读，正式轮腿固件还没有在启动时读取它。下一步需要把参数读取接入 `DM-balanceV1`，才能让这些值实际参与轮腿控制。

## 编译与烧录

软件“固件编译/烧录”页提供两个独立按钮：

- `编译固件`：只调用 Keil 编译，不烧录。
- `烧录固件`：只调用 PyOCD 烧录，不编译。

对应独立脚本：

```text
tools/motor-tuner/build_bridge.bat
tools/motor-tuner/flash_bridge.bat
```

也可以直接双击运行。烧录前会自动擦除固件占用扇区并复位 MCU；软件会先断开自身串口连接。

需要本机安装：

```text
D:\singlechip\keil5_software\UV4\UV4.exe
```

如果 Keil 在其他位置，设置环境变量 `KEIL_UV4` 指向 `UV4.exe`。PyOCD 由 `run.bat` 自动安装。

## 协议

帧格式：

```text
magic A5 5A
version 1 byte
command 1 byte
sequence 2 bytes little-endian
payload length 2 bytes little-endian
payload <= 512 bytes
CRC16-CCITT-FALSE 2 bytes little-endian
```

CRC 覆盖 `version`、`command`、`sequence`、`length` 和 `payload`。

主要命令：

| 命令 | 值 | 说明 |
|---|---:|---|
| PING | 0x01 | 链路心跳 |
| ACK | 0x03 | 确认 |
| NACK | 0x04 | 拒绝 |
| CAN_TX | 0x10 | PC 请求发送一帧 CAN |
| CAN_RX | 0x11 | MCU 上报一帧 CAN |
| CAN_STREAM_START | 0x12 | 打开 CAN 事件流 |
| CAN_STREAM_STOP | 0x13 | 关闭 CAN 事件流 |
| MOTOR_PARAM_READ | 0x20 | 读取电机寄存器 |
| MOTOR_PARAM_WRITE | 0x21 | 写入电机寄存器 |
| MCU_CONFIG_GET | 0x30 | 读取 MCU 配置 |
| MCU_CONFIG_SET | 0x31 | 设置 MCU 配置 |
| MCU_CONFIG_SAVE | 0x32 | 保存到 Flash |
| MCU_CONFIG_RESET | 0x33 | 恢复默认配置 |
| MCU_CONFIG_DATA | 0x34 | MCU 返回的参数数据 |

MCU 参数 payload（80 字节）：

```text
magic u32 (0x4D434647) | version u16 | count u16
每个电机 12 字节：
bus u8 | control_id u8 | mst_id u8 | enabled u8
direction f32 | torque_limit f32
```

CAN 帧 payload：

```text
bus u8 | can_id u32 | flags u8 | dlc u8 | data[8] | timestamp_ms u32
```

## 下一步

1. 用真实串口连接桥接固件，验证六台电机反馈和 MCU 参数掉电保存。
2. 增加电机寄存器读取/写入页面。
3. 将 80 字节参数读取接入正式轮腿固件，让 ID、方向、限幅真正参与控制。
4. 增加参数双备份和版本迁移，避免烧录或擦除时丢失配置。
5. 打包 `MotorTuner.exe`。
6. 将桥接和维护功能合并进正式轮腿固件，或保留为独立调试固件。

## 安全限制

- 真实电机模式下，电机运动前必须架空或可靠固定。
- 不要在未确认 ID、反馈 ID、方向、零点和限幅前运行平衡程序。
- PC 端定时发送只用于调试，不作为实时闭环控制器。
- 写电机 ID/MST ID 和保存零点前必须确认目标电机。
