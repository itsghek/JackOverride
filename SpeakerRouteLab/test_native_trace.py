import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from native_trace import commands, inspect


class NativeTraceTests(unittest.TestCase):
    def test_reads_bounded_load_command(self):
        header = struct.pack("<IIIIIIII", 0xFEEDFACF, 0x1000007, 3, 2, 1, 8, 0, 0)
        self.assertEqual(list(commands(header + struct.pack("<II", 7, 8), 0)),
                         [(7, 32, 8)])

    def test_rejects_non_macho_header(self):
        with self.assertRaises(ValueError):
            list(commands(bytes(32), 0))

    def test_rejects_short_command(self):
        header = struct.pack("<IIIIIIII", 0xFEEDFACF, 0x1000007, 3, 2, 1, 8, 0, 0)
        with self.assertRaises(ValueError):
            list(commands(header + struct.pack("<II", 7, 4), 0))

    def test_rejects_out_of_bounds_command(self):
        header = struct.pack("<IIIIIIII", 0xFEEDFACF, 0x1000007, 3, 2, 1, 8, 0, 0)
        with self.assertRaises(ValueError):
            list(commands(header + struct.pack("<II", 7, 4096), 0))

    def test_missing_bundle_reports_requested_identifier(self):
        header = struct.pack("<IIIIIIII", 0xFEEDFACF, 0x1000007, 3, 2, 0, 0, 0, 0)
        with tempfile.TemporaryDirectory(prefix="cs4208-collection-test-") as directory:
            path = Path(directory) / "empty.kc"
            path.write_bytes(header)
            with patch("native_trace.COLLECTION", path):
                with self.assertRaisesRegex(ValueError, "com.apple.driver.AppleHDA not found"):
                    inspect("anything", False)
                with self.assertRaisesRegex(ValueError, "com.apple.iokit.IOAudioFamily not found"):
                    inspect("anything", False, bundle_id="com.apple.iokit.IOAudioFamily")


if __name__ == "__main__":
    unittest.main()
