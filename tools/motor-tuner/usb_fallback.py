"""Work around ST-Link clones without readable USB string descriptors.

Some ST-Link V2 clones enumerate under Windows with WinUSB but return
"no langid" when libusb tries to read the serial/manufacturer/product strings.
PyOCD silently skips those probes. The fallback values let PyOCD open the
device; they are used only when the descriptor read itself fails.
"""

from __future__ import annotations


def install_descriptor_fallback() -> None:
    try:
        import usb.core
    except ImportError:
        return

    fallbacks = {
        "serial_number": "UNKNOWN",
        "manufacturer": "STMicroelectronics",
        "product": "STM32 STLink",
    }
    for name, fallback in fallbacks.items():
        prop = getattr(usb.core.Device, name, None)
        if not isinstance(prop, property) or prop.fget is None:
            continue
        original = prop.fget

        def safe_get(self, _original=original, _fallback=fallback):
            try:
                return _original(self)
            except Exception:
                return _fallback

        setattr(usb.core.Device, name, property(safe_get))
