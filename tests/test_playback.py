"""Exact equivalence check for all pre-rendered frames on a native Windows build."""

import ctypes as ct
import sys
import unittest
from pathlib import Path

CLIENT = Path(__file__).resolve().parents[1] / "client"
sys.path.insert(0, str(CLIENT))
import motion
import playback


@unittest.skipUnless(
    sys.platform == "win32" and (CLIENT / "pyreader_frames.dll").exists(),
    "Compile the optional player first with python compile_player.py",
)
class NativePlayerTests(unittest.TestCase):
    def setUp(self):
        self.lib = ct.WinDLL(str(CLIENT / "pyreader_frames.dll"))
        self.lib.decode.argtypes = (ct.c_char_p, ct.c_uint, ct.c_void_p, ct.c_uint)
        self.lib.decode.restype = ct.c_int

    def test_raw_blocks_match_reference_decoder(self):
        archive = motion.FramePack(CLIENT / "art" / "models.zip")
        self.addCleanup(archive.close)
        for model, (width, height) in enumerate(motion.SIZES):
            count = width * height * 4
            output = ct.create_string_buffer(count)
            for number in range(motion.WAVE if model == 4 else motion.STEPS):
                data = archive.read(f"{model}/{number}")
                self.assertEqual(self.lib.decode(data, len(data), output, count), 1)
                self.assertTrue(output.raw == motion.pixels(archive, model, number), (model, number))

    def test_invalid_block_is_rejected(self):
        output = ct.create_string_buffer(8)
        for data in (b"", b"\xff", b"\x11X\x00\x00", b"\x11A\x02\x00", b"\x90ABCDEFGHI", b"\xf0\xff"):
            self.assertEqual(self.lib.decode(data, len(data), output, 8), 0)

    def test_abi_sizes(self):
        self.assertEqual(ct.sizeof(playback.Sample), 16)
        self.assertEqual(ct.sizeof(playback.Frame), 16)
        self.assertEqual(ct.sizeof(playback.Target), 16)


if __name__ == "__main__":
    unittest.main()
