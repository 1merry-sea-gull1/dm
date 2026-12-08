"""Binary wire format for the six-motor configuration stored on the MCU.

Wire layout (little endian, 80 bytes):

    magic u32 = 0x4D434647 ("MCFG")
    version u16 = 1
    count u16 = 6
    for each motor, 12 bytes:
        bus u8 | control_id u8 | mst_id u8 | enabled u8
        direction f32 | torque_limit f32
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass

MAGIC = 0x4D434647
VERSION = 1
MOTOR_COUNT = 6
WIRE_SIZE = 80

MOTOR_STRUCT = struct.Struct("<BBBBff")
CONFIG_HEADER = struct.Struct("<IHH")

DEFAULT_MOTORS = [
    {"number": 1, "role": "右侧关节 0", "bus": 0, "control_id": 0x01, "mst_id": 0x11, "enabled": 1, "direction": 1.0, "torque_limit": 3.0},
    {"number": 2, "role": "右侧轮毂", "bus": 0, "control_id": 0x02, "mst_id": 0x12, "enabled": 1, "direction": 1.0, "torque_limit": 1.0},
    {"number": 3, "role": "右侧关节 1", "bus": 0, "control_id": 0x03, "mst_id": 0x13, "enabled": 1, "direction": 1.0, "torque_limit": 3.0},
    {"number": 4, "role": "左侧关节 0", "bus": 1, "control_id": 0x04, "mst_id": 0x14, "enabled": 1, "direction": 1.0, "torque_limit": 3.0},
    {"number": 5, "role": "左侧轮毂", "bus": 1, "control_id": 0x05, "mst_id": 0x15, "enabled": 1, "direction": 1.0, "torque_limit": 1.0},
    {"number": 6, "role": "左侧关节 1", "bus": 1, "control_id": 0x06, "mst_id": 0x16, "enabled": 1, "direction": 1.0, "torque_limit": 3.0},
]


@dataclass(frozen=True)
class McuMotorConfig:
    bus: int
    control_id: int
    mst_id: int
    enabled: int
    direction: float
    torque_limit: float


def default_motor_configs() -> list[McuMotorConfig]:
    return [McuMotorConfig(
        bus=int(item["bus"]),
        control_id=int(item["control_id"]),
        mst_id=int(item["mst_id"]),
        enabled=int(item.get("enabled", 1)),
        direction=float(item["direction"]),
        torque_limit=float(item["torque_limit"]),
    ) for item in DEFAULT_MOTORS]


def encode_wire(configs: list[McuMotorConfig]) -> bytes:
    if len(configs) != MOTOR_COUNT:
        raise ValueError(f"必须提供 {MOTOR_COUNT} 个电机配置")
    payload = bytearray(CONFIG_HEADER.pack(MAGIC, VERSION, MOTOR_COUNT))
    for item in configs:
        if item.bus not in (0, 1):
            raise ValueError("总线必须是 CAN1 或 CAN2")
        if not 1 <= item.control_id <= 127:
            raise ValueError("控制 ID 超出范围")
        if not 0 <= item.mst_id <= 0x7FF:
            raise ValueError("反馈 ID 超出范围")
        if item.enabled not in (0, 1):
            raise ValueError("启用状态必须是 0 或 1")
        if abs(item.direction) != 1.0:
            raise ValueError("方向必须是 +1 或 -1")
        if not (0.05 <= item.torque_limit <= 20.0) or not math.isfinite(item.torque_limit):
            raise ValueError("扭矩限幅超出 0.05～20 N·m")
        payload.extend(MOTOR_STRUCT.pack(
            item.bus,
            item.control_id,
            item.mst_id,
            item.enabled,
            item.direction,
            item.torque_limit,
        ))
    if len(payload) != WIRE_SIZE:
        raise ValueError("MCU 配置编码长度错误")
    return bytes(payload)


def decode_wire(payload: bytes) -> list[McuMotorConfig]:
    if len(payload) != WIRE_SIZE:
        raise ValueError(f"MCU 配置长度应为 {WIRE_SIZE} 字节，实际 {len(payload)}")
    magic, version, count = CONFIG_HEADER.unpack_from(payload)
    if magic != MAGIC or version != VERSION or count != MOTOR_COUNT:
        raise ValueError("MCU 配置头不匹配")
    items: list[McuMotorConfig] = []
    offset = CONFIG_HEADER.size
    for _ in range(MOTOR_COUNT):
        bus, control_id, mst_id, enabled, direction, torque_limit = MOTOR_STRUCT.unpack_from(payload, offset)
        offset += MOTOR_STRUCT.size
        items.append(McuMotorConfig(
            bus=bus,
            control_id=control_id,
            mst_id=mst_id,
            enabled=enabled,
            direction=direction,
            torque_limit=torque_limit,
        ))
    return items
