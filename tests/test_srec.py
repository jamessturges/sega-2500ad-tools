import tempfile
import unittest
from pathlib import Path

from sega2500ad import srec


def _rec(rtype: str, addr: int, payload: bytes) -> str:
    alen = {"1": 2, "2": 3, "3": 4}[rtype]
    body = bytes([alen + len(payload) + 1]) + addr.to_bytes(alen, "big") + payload
    return f"S{rtype}" + (body + bytes([(~sum(body)) & 0xFF])).hex().upper()


class TestSRec(unittest.TestCase):
    def test_parse_and_validate(self) -> None:
        s0_body = bytes([4, 0x00, 0x00, 0x41])
        s0 = "S0" + (s0_body + bytes([(~sum(s0_body)) & 0xFF])).hex().upper()
        s5_body = bytes([3, 0x00, 0x03])
        s5 = "S5" + (s5_body + bytes([(~sum(s5_body)) & 0xFF])).hex().upper()
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "T.S28"
            p.write_text(
                "\r\n".join([s0, _rec("1", 0x100, b"\x11\x22"), _rec("2", 0x200, b"\x33\x44\x55\x66"), _rec("3", 0x204, b"\x77\x88"), s5, "S804000000FB", "\x1a", "JUNK"]) + "\r\n",
                encoding="ascii",
            )
            self.assertEqual(srec.srec_bounds(p), (0x100, 0x206, 3, 8))

            for bad in ("S20200FD\n", "S1 04 00 00 11 EA\n", _rec("2", 0x1000, b"\x4E\x71")[:-1] + "0\n"):
                bp = Path(tmp) / "BAD.S28"
                bp.write_text(bad, encoding="ascii")
                with self.assertRaises(ValueError):
                    srec.parse_srec(bp)

    def test_assemble_checksum_split_and_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            s = Path(tmp) / "C.S28"
            b = Path(tmp) / "B.BIN"
            s.write_text(_rec("2", 0x200, b"\x00\x01\x00\x02") + "\n", encoding="ascii")
            b.write_bytes(b"\xAA" * 0x40)

            r_ff = srec.assemble_rom(0x400, [srec.BinaryOverlay(b, 0), srec.SRecOverlay(s)], fill=0xFF)
            r_00 = srec.assemble_rom(0x400, [srec.SRecOverlay(s)], fill=0x00)
            self.assertEqual(r_ff[0x3F:0x41], b"\xAA\xFF")
            self.assertNotEqual(srec.md_checksum(r_ff)[1], srec.md_checksum(r_00)[1])

            patched = srec.patch_md_checksum(r_ff)
            self.assertEqual(*srec.md_checksum(patched))

            self.assertEqual(
                srec.assemble_rom(8, [srec.BytesOverlay(b"\x11\x22\x33\x44", 6)], strict_bounds=False),
                b"\xFF\xFF\xFF\xFF\xFF\xFF\x11\x22",
            )
            with self.assertRaises(ValueError):
                srec.assemble_rom(16, [srec.BinaryOverlay(b, 0, src_offset=-1)])
            with self.assertRaises(ValueError):
                srec.md_checksum(b"\x00" * 0x100)
            with self.assertRaises(ValueError):
                srec.md_checksum(b"\x00" * 0x201)

        data = bytes(range(16))
        even, odd = srec.split_even_odd(data)
        self.assertEqual(srec.merge_even_odd(even, odd), data)

        self.assertTrue(srec.diff_bytes(data, data).exact_match)
        rep = srec.diff_bytes(b"\x00\x11\x22\x33", b"\x00\xFF\x22\xEE")
        self.assertEqual((rep.diff_count, rep.first_diff, rep.last_diff), (2, 1, 3))


if __name__ == "__main__":
    unittest.main()
