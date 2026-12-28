"""Offline checks using only the public Evolve recovery archive."""

import hashlib
from pathlib import Path
import tarfile
import unittest
import zlib

from scripts.check_evolve_backup import HEADER, check_bootloader, crc16_cms


class BackupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        recovery = Path(__file__).resolve().parents[2] / "firmware/recovery"
        with tarfile.open(recovery / "evolve-reference-firmware-bk7231n-v1.0.tar.gz") as archive:
            cls.image = archive.extractfile(archive.getmembers()[0]).read()
        expected = (recovery / "SHA256SUMS").read_text().split()[0]
        if hashlib.sha256(cls.image).hexdigest() != expected:
            raise ValueError("recovery fixture checksum mismatch")

    def test_reference(self):
        check_bootloader(self.image)

    def test_wrong_size(self):
        for image in (self.image[4096:], self.image + b"x"):
            with self.assertRaisesRegex(ValueError, "raw bytes"):
                check_bootloader(image)

    def test_bad_frame(self):
        image = bytearray(self.image)
        image[246] ^= 4
        with self.assertRaisesRegex(ValueError, "CRC16"):
            check_bootloader(image)

    def test_valid_frame_with_changed_data(self):
        for offset, error in ((0, "payload CRC32"), (HEADER, "header CRC32")):
            with self.subTest(offset=offset):
                image = bytearray(self.image)
                image[offset] ^= 1
                crc = crc16_cms(image[offset:offset + 32])
                image[offset + 32:offset + 34] = crc.to_bytes(2, "big")
                with self.assertRaisesRegex(ValueError, error):
                    check_bootloader(image)

    def test_incorrect_fnv_with_valid_header_crc(self):
        image = bytearray(self.image)
        # Header field offsets 80 and 92 both fall in the third frame.
        start = HEADER + 68
        image[start + 16] ^= 1
        data = image[HEADER:HEADER + 32] + image[HEADER + 34:HEADER + 66] + image[start:start + 28]
        image[start + 28:start + 32] = zlib.crc32(data).to_bytes(4, "little")
        image[start + 32:start + 34] = crc16_cms(image[start:start + 32]).to_bytes(2, "big")
        with self.assertRaisesRegex(ValueError, "FNV-1a"):
            check_bootloader(image)
