#!/usr/bin/env python3
"""Check the documented Evolve bootloader in a local 2 MiB raw flash image."""

import argparse
import hashlib
from pathlib import Path
import struct
import zlib


FLASH_SIZE = 0x200000
BOOT_END = 0x11000
HEADER = BOOT_END - 3 * 34
REGIONS = (
    ("bootloader", 0, BOOT_END),
    ("app", BOOT_END, 0x12A000),
    ("OTA/download", 0x12A000, 0x1D0000),
    ("calibration", 0x1D0000, 0x1D1000),
    ("remaining storage", 0x1D1000, FLASH_SIZE),
)


def crc16_cms(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ (0x8005 if crc & 0x8000 else 0)) & 0xFFFF
    return crc


def unframe(image, start, count):
    payload = bytearray()
    for offset in range(start, start + count * 34, 34):
        block = image[offset:offset + 32]
        stored = int.from_bytes(image[offset + 32:offset + 34], "big")
        if crc16_cms(block) != stored:
            raise ValueError(f"CRC16 mismatch in frame at {offset:#08x}")
        payload.extend(block)
    return bytes(payload)


def check_bootloader(image):
    if len(image) != FLASH_SIZE:
        raise ValueError(f"expected {FLASH_SIZE} raw bytes, got {len(image)}")
    header = unframe(image, HEADER, 3)
    if zlib.crc32(header[:92]) != int.from_bytes(header[92:], "little"):
        raise ValueError("RBL header CRC32 mismatch")
    if header[:4] != b"RBL\0" or header[12:28].split(b"\0")[0] != b"bootloader":
        raise ValueError("expected a bootloader RBL header at 0x010f9a")

    crc, fnv, raw_size, padded_size = struct.unpack_from("<4I", header, 76)
    # Only the layout verified against the repository's Evolve reference.
    if (raw_size, padded_size) != (59932, 59936):
        raise ValueError("unsupported bootloader layout (check the hardware revision)")
    payload = unframe(image, 0, padded_size // 32)[:raw_size]
    # The packer includes four 0x04 bytes in the CRC calculation only.
    if zlib.crc32(payload + b"\x04" * 4) != crc:
        raise ValueError("bootloader payload CRC32 mismatch")
    value = 0x811C9DC5
    for byte in payload:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    if value != fnv:
        raise ValueError("bootloader payload FNV-1a mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="raw Evolve flash image")
    args = parser.parse_args()
    try:
        with args.image.open("rb") as source:
            image = source.read(FLASH_SIZE + 1)
        check_bootloader(image)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Check failed: {error}\n")
    print("Bootloader checks passed (RBL header, 1873 payload frames, CRC32, FNV-1a).")
    print("SHA-256 inventory only. Other regions have no validation in this check.")
    for name, start, end in (("full image", 0, FLASH_SIZE), *REGIONS):
        print(f"{start:#08x}..{end - 1:#08x}  {hashlib.sha256(image[start:end]).hexdigest()}  {name}")


if __name__ == "__main__":
    main()
