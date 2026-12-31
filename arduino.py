"""Finds the Arduino and builds the messages for it."""
import sys


def packet(levels):
    return bytes([255, *levels])   # 255 marks the start, levels stop at 254


def find_port():
    from serial.tools import list_ports
    for p in list_ports.comports():
        name = p.device.lower()
        if any(k in name for k in ("usbmodem", "usbserial", "ttyacm", "ttyusb")):
            return p.device
        if "arduino" in (p.description or "").lower() or "CH340" in (p.description or ""):
            return p.device
    sys.exit("No Arduino found. Plug it in, or pass --port (see --list).")
