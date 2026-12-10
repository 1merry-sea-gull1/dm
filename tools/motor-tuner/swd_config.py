"""Read/write MCU parameters and flash firmware over ST-Link/SWD.

Usage:
    python swd_config.py read
    python swd_config.py write < config.json
    python swd_config.py flash <firmware.hex>

The JSON format for write is:
    {"motors": [{"bus": 0, "control_id": 1, "mst_id": 17,
                 "enabled": 1, "direction": 1.0, "torque_limit": 3.0}, ...]}

This helper intentionally emits one JSON object on stdout so the GUI can run it
as a subprocess. PyOCD logging is kept at ERROR level.
"""

from __future__ import annotations

import io
import json
import logging
import struct
import sys
import zlib
from pathlib import Path

from usb_fallback import install_descriptor_fallback

install_descriptor_fallback()

from pyocd.core.helpers import ConnectHelper
from pyocd.flash.file_programmer import FileProgrammer

from motor_tuner.mcu_config import (
    MAGIC,
    MOTOR_COUNT,
    VERSION,
    WIRE_SIZE,
    McuMotorConfig,
    decode_wire,
    default_motor_configs,
    encode_wire,
)

PARAM_ADDRESS = 0x080E0000
RECORD_SIZE = 128
HEADER = struct.Struct("<IHH")
CRC_SIZE = 4


def _record_from_motors(motors: list[McuMotorConfig]) -> bytes:
    payload = encode_wire(motors)
    record = bytearray(HEADER.pack(MAGIC, VERSION, MOTOR_COUNT))
    record.extend(payload)
    record.extend(struct.pack("<I", zlib.crc32(record[: HEADER.size + WIRE_SIZE]) & 0xFFFFFFFF))
    return bytes(record) + b"\xFF" * (RECORD_SIZE - len(record))


def _parse_record(raw: bytes) -> tuple[bool, list[McuMotorConfig], str]:
    if len(raw) < HEADER.size + WIRE_SIZE + CRC_SIZE:
        return False, default_motor_configs(), "Flash 参数长度不足"

    magic, version, count = HEADER.unpack_from(raw)
    if (magic != MAGIC) or (version != VERSION) or (count != MOTOR_COUNT):
        return False, default_motor_configs(), "Flash 中没有有效参数头"

    stored_crc = struct.unpack_from("<I", raw, HEADER.size + WIRE_SIZE)[0]
    calculated_crc = zlib.crc32(raw[: HEADER.size + WIRE_SIZE]) & 0xFFFFFFFF
    if stored_crc != calculated_crc:
        return False, default_motor_configs(), "MCU 参数 CRC 不匹配"

    try:
        motors = decode_wire(raw[HEADER.size : HEADER.size + WIRE_SIZE])
    except ValueError as exc:
        return False, default_motor_configs(), str(exc)

    return True, motors, "OK"


def _motor_dicts(motors: list[McuMotorConfig]) -> list[dict]:
    return [
        {
            "bus": m.bus,
            "control_id": m.control_id,
            "mst_id": m.mst_id,
            "enabled": m.enabled,
            "direction": m.direction,
            "torque_limit": m.torque_limit,
        }
        for m in motors
    ]


def _open_session():
    logging.getLogger("pyocd").setLevel(logging.ERROR)
    session = ConnectHelper.session_with_chosen_probe(
        blocking=False,
        return_first=True,
        options={
            "target_override": "stm32h723xx",
            "connect_mode": "halt",
            "frequency": 1000000,
        },
    )
    if session is None:
        raise RuntimeError("没有检测到 ST-Link")
    session.open()
    return session


def read_config() -> dict:
    session = _open_session()
    try:
        target = session.target
        target.halt()
        raw = bytes(target.read_memory_block8(PARAM_ADDRESS, RECORD_SIZE))
        target.resume()
        valid, motors, message = _parse_record(raw)
        return {
            "ok": True,
            "valid": valid,
            "motors": _motor_dicts(motors),
            "message": message,
        }
    finally:
        session.close()


def write_config(data: dict, reset: bool = True) -> dict:
    source_motors = data.get("motors")
    if not isinstance(source_motors, list) or len(source_motors) != MOTOR_COUNT:
        raise ValueError(f"必须提供 {MOTOR_COUNT} 个电机参数")

    motors = []
    for item in source_motors:
        motors.append(McuMotorConfig(
            bus=int(item["bus"]),
            control_id=int(item["control_id"]),
            mst_id=int(item["mst_id"]),
            enabled=int(item.get("enabled", 1)),
            direction=float(item["direction"]),
            torque_limit=float(item["torque_limit"]),
        ))

    record = _record_from_motors(motors)
    session = _open_session()
    try:
        target = session.target
        target.halt()
        programmer = FileProgrammer(
            session,
            chip_erase="sector",
            keep_unwritten=True,
            no_reset=True,
        )
        programmer.program(io.BytesIO(record), file_format="bin", base_address=PARAM_ADDRESS)

        verify_raw = bytes(target.read_memory_block8(PARAM_ADDRESS, RECORD_SIZE))
        valid, verified_motors, message = _parse_record(verify_raw)
        if reset:
            target.reset()
            target.resume()
        else:
            target.resume()
        if not valid:
            raise RuntimeError(f"写入后校验失败: {message}")

        return {
            "ok": True,
            "valid": True,
            "motors": _motor_dicts(verified_motors),
            "message": "参数已写入 MCU Flash 并复位" if reset else "参数已写入 MCU Flash，未复位",
        }
    finally:
        session.close()


def flash_firmware(path: str) -> dict:
    image = Path(path)
    if not image.exists():
        raise FileNotFoundError(str(image))

    session = _open_session()
    try:
        target = session.target
        target.halt()
        programmer = FileProgrammer(
            session,
            chip_erase="sector",
            smart_flash=False,
            keep_unwritten=False,
            no_reset=True,
        )
        programmer.program(str(image))
        target.reset()
        target.resume()
        return {"ok": True, "message": f"固件已烧录并复位: {image.name}"}
    finally:
        session.close()


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in ("read", "write", "flash"):
        print(json.dumps({"ok": False, "error": "用法: swd_config.py read|write|flash"}, ensure_ascii=True))
        return 2

    try:
        command = sys.argv[1]
        if command == "read":
            result = read_config()
        elif command == "write":
            result = write_config(json.load(sys.stdin), reset=("--no-reset" not in sys.argv))
        else:
            if len(sys.argv) < 3:
                raise ValueError("缺少固件路径")
            result = flash_firmware(sys.argv[2])
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except Exception as exc:  # noqa: BLE001 - GUI needs the complete error message
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
