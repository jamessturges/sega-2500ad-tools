import tempfile
import unittest
from pathlib import Path

from sega2500ad import makbin


class TestMakBin(unittest.TestCase):
    def test_pack_bank_info_and_subdirs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.bin").write_bytes(b"\x11\x22\x33\x44")
            sub = root / "sub"
            sub.mkdir()
            (sub / "b.bin").write_bytes(b"\xAA\xBB\xCC\xDD\xEE")
            m = root / "T.MBN"
            m.write_text(
                "@NAME\tOUT.BIN\r\n@INFO\tOUT.INF\r\n@OFFSET\t1000\r\n@SIZE\t20\r\n"
                "#A.BIN\t1000\t100F\r\n#SUB\\B.BIN\t1010\t101F\r\n\x1a\r\nJUNK\r\n",
                encoding="ascii",
            )
            buf, info, out_bin, out_info = makbin.pack_bank(m)
            self.assertEqual(len(buf), 0x20)
            self.assertEqual(buf[:4], b"\x11\x22\x33\x44")
            self.assertEqual(buf[4:0x10], b"\x00" * 12)
            self.assertEqual(buf[0x10:0x15], b"\xAA\xBB\xCC\xDD\xEE")
            self.assertEqual(out_bin.read_bytes(), buf)
            self.assertIsNotNone(out_info)
            self.assertIn("0x000001004 - 0x00000100f            0xc(12) byte(s)", info)
            self.assertIn("0x000001015 - 0x00000101f            0xb(11) byte(s)", info)

    def test_errors(self) -> None:
        for bad in (
            "@NAME\tA\n@NAME\tB\n@OFFSET\t0\n@SIZE\t10\n",
            "@NAME\tA\n@OFFSET\t-10\n@SIZE\t10\n",
            "@NAME\tA\n@OFFSET\t0\n@SIZE\t-10\n",
            "@NAME\tA\n@OFFSET\t0\n@SIZE\t10\n#X\t8\t4\n",
        ):
            with self.assertRaises(ValueError):
                makbin.parse_manifest(bad)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "BIG.BIN").write_bytes(b"\x00" * 17)
            (root / "A.BIN").write_bytes(b"\x00" * 8)
            (root / "B.BIN").write_bytes(b"\x00" * 4)

            for text, pattern in (
                ("@NAME\tO\n@OFFSET\t0\n@SIZE\t100\n#BIG.BIN\t0\tF\n", "LIMIT OVER"),
                ("@NAME\tO\n@OFFSET\t0\n@SIZE\t100\n#A.BIN\t0\t20\n#B.BIN\t4\t20\n", "OVER LAP"),
                ("@NAME\tO\n@OFFSET\t100\n@SIZE\t10\n#A.BIN\t10C\t120\n", "SIZE OVER"),
            ):
                m = root / "E.MBN"
                m.write_text(text, encoding="ascii")
                with self.assertRaisesRegex(ValueError, pattern):
                    makbin.pack_bank(m)

    def test_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            out = root / "out"
            src.mkdir()
            out.mkdir()
            (root / "secret.bin").write_bytes(b"\x01\x02")
            (src / "a.bin").write_bytes(b"\x03\x04")

            for text in (
                "@NAME\t../escape.bin\n@OFFSET\t0\n@SIZE\t4\n#a.bin\t0\t3\n",
                "@NAME\tok.bin\n@INFO\t/tmp/escape.inf\n@OFFSET\t0\n@SIZE\t4\n#a.bin\t0\t3\n",
                "@NAME\tok.bin\n@OFFSET\t0\n@SIZE\t4\n#../secret.bin\t0\t3\n",
                "@NAME\tok.bin\n@OFFSET\t0\n@SIZE\t4\n#C:\\secret.bin\t0\t3\n",
            ):
                m = root / "BADPATH.MBN"
                m.write_text(text, encoding="ascii")
                with self.assertRaises(ValueError):
                    makbin.pack_bank(m, base_dir=src, out_dir=out)
            self.assertFalse((root / "escape.bin").exists())


if __name__ == "__main__":
    unittest.main()
