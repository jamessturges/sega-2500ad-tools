import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from sega2500ad import cli


def _rec(rtype: str, addr: int, payload: bytes) -> str:
    alen = {"1": 2, "2": 3, "3": 4}[rtype]
    body = bytes([alen + len(payload) + 1]) + addr.to_bytes(alen, "big") + payload
    return f"S{rtype}" + (body + bytes([(~sum(body)) & 0xFF])).hex().upper()


class TestCLI(unittest.TestCase):
    def test_srec_merge_order_and_at_in_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "dir@v1"
            root.mkdir()
            base = root / "base@1.bin"
            patch = root / "patch.s28"
            out = root / "out.gen"
            base.write_bytes(b"\xAA" * 0x20)
            patch.write_text(_rec("2", 0x04, b"\xDE\xAD") + "\n", encoding="ascii")

            with contextlib.redirect_stdout(io.StringIO()):
                rc = cli.main(["srec", "merge", "-o", str(out), "--size", "0x20", "--bin", str(base), "--srec", str(patch)])
            self.assertEqual(rc, 0)
            data = out.read_bytes()
            self.assertEqual(data[:4], b"\xAA" * 4)
            self.assertEqual(data[4:6], b"\xDE\xAD")

    def test_cf_modes_and_flag_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sym = root / "MOD.SYM"
            equ = root / "MOD.EQU"
            evt = root / "MOD.EVT"
            hx = root / "DRV.HEX"
            hhh = root / "DRV.HHH"
            sym.write_text(" alpha 0001000h\r\n", encoding="ascii")
            hx.write_text(":020000001122CB\r\n:00000001FF\r\n", encoding="ascii")

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["cf", "-eb", str(sym), str(equ), "--add-offset", "$100"]), 0)
                self.assertEqual(cli.main(["cf", "-zb", str(sym), str(evt)]), 0)
                self.assertEqual(cli.main(["cf", "-d", str(hx), str(hhh), "--label", "drv"]), 0)
            self.assertIn("$001100", equ.read_text(encoding="ascii"))
            self.assertEqual(evt.read_bytes(), b" alpha 0001000h\r\n")
            self.assertEqual(hhh.read_bytes(), b"drv:\r\n\tdc.b\t$011,$022\r\n")

            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["cf", "-eb", str(sym), str(equ), "--label", "x"]), 1)
                self.assertEqual(cli.main(["cf", "-zb", str(sym), str(evt), "--add-offset", "10"]), 1)
                self.assertEqual(cli.main(["cf", "-d", str(hx), str(hhh), "--offset-expr", "$10"]), 1)
                with self.assertRaises(SystemExit) as ctx:
                    cli.main(["cf", "-eb", str(sym), str(equ), "--add-offset", "10", "--offset-expr", "$20"])
                self.assertEqual(ctx.exception.code, 2)

    def test_srec_checksum_diff_split_makbin_and_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rom = root / "test.gen"
            fixed = root / "fixed.gen"
            even = root / "test.even"
            odd = root / "test.odd"
            rom.write_bytes(b"\x00" * 0x200 + b"\x11\x22\x33\x44")

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["srec", "checksum", str(rom)]), 1)
                self.assertEqual(cli.main(["srec", "checksum", str(rom), "--fix", "-o", str(fixed)]), 0)
                self.assertEqual(cli.main(["srec", "checksum", str(fixed)]), 0)
                self.assertEqual(cli.main(["srec", "diff", str(fixed), str(fixed)]), 0)
                self.assertEqual(cli.main(["srec", "diff", str(rom), str(fixed)]), 1)
                self.assertEqual(cli.main(["srec", "split-eo", str(fixed), str(even), str(odd)]), 0)
            self.assertEqual(even.stat().st_size, 0x102)
            self.assertEqual(odd.stat().st_size, 0x102)

            src_dir = root / "src"
            out_dir = root / "out"
            src_dir.mkdir()
            (src_dir / "A.BIN").write_bytes(b"\xDE\xAD")
            mbn = root / "B.MBN"
            mbn.write_text("@NAME\tB.BIN\n@INFO\tB.INF\n@OFFSET\t0\n@SIZE\t4\n#A.BIN\t0\t3\n", encoding="ascii")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["makbin", str(mbn), "--base-dir", str(src_dir), "--out-dir", str(out_dir)]), 0)
            self.assertEqual((out_dir / "B.BIN").read_bytes(), b"\xDE\xAD\x00\x00")

        for bad_args in (["srec", "info", "/nonexistent.s28"], ["run", "--"]):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(cli.main(bad_args), 1)
            self.assertTrue(err.getvalue().startswith("error:"))

    def test_end_to_end_synthetic_pipeline(self) -> None:
        import struct

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sym = root / "PROJ.SYM"
            equ = root / "PROJ.EQU"
            evt = root / "PROJ.EVT"
            hx = root / "DATA.HEX"
            hhh = root / "DATA.HHH"
            base = root / "BASE.BIN"
            code = root / "CODE.S28"
            rom = root / "OUT.GEN"
            even = root / "OUT.EVEN"
            odd = root / "OUT.ODD"

            sym.write_bytes(b"\xe0" + b"entry".ljust(32, b"\x00") + struct.pack(">IH", 0x200, 0) + b"\xff")
            hx.write_text(":040000001122334452\r\n:00000001FF\r\n", encoding="ascii")
            base.write_bytes(b"\x00" * 0x200)
            code.write_text(_rec("2", 0x200, b"\x4E\x71\x4E\x75") + "\n", encoding="ascii")

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["cf", "-eb", str(sym), str(equ)]), 0)
                self.assertEqual(cli.main(["cf", "-zb", str(sym), str(evt)]), 0)
                self.assertEqual(cli.main(["cf", "-d", str(hx), str(hhh), "--label", "syn"]), 0)
                self.assertEqual(
                    cli.main(["srec", "merge", "-o", str(rom), "--size", "0x400", "--bin", f"{base}@0x0", "--srec", str(code), "--fix-checksum"]),
                    0,
                )
                self.assertEqual(cli.main(["srec", "checksum", str(rom)]), 0)
                self.assertEqual(cli.main(["srec", "split-eo", str(rom), str(even), str(odd)]), 0)
                self.assertEqual(cli.main(["srec", "diff", str(rom), str(rom)]), 0)

            self.assertEqual(equ.read_bytes(), b"entry\t\tequ\t$000200\r\n")
            self.assertEqual(evt.read_bytes(), b" entry 0000200h\r\n")
            self.assertEqual(hhh.read_bytes(), b"syn:\r\n\tdc.b\t$011,$022,$033,$044\r\n")
            self.assertEqual(rom.read_bytes()[0x200:0x205], b"\x4E\x71\x4E\x75\xFF")
            self.assertEqual((even.stat().st_size, odd.stat().st_size), (0x200, 0x200))


if __name__ == "__main__":
    unittest.main()
