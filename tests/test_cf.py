import struct
import tempfile
import unittest
from pathlib import Path

from sega2500ad import cf


def _sym_bin(entries: list[tuple[str, int, int]]) -> bytes:
    buf = bytearray([0xE0])
    for name, addr, sec in entries:
        buf.extend(name.encode("ascii")[:32].ljust(32, b"\x00"))
        buf.extend(struct.pack(">IH", addr, sec))
    buf.append(0xFF)
    return bytes(buf)


def _ihex(addr: int, rtype: int, payload: bytes) -> str:
    raw = bytes([len(payload), (addr >> 8) & 0xFF, addr & 0xFF, rtype]) + payload
    return ":" + (raw + bytes([(-sum(raw)) & 0xFF])).hex().upper()


class TestCF(unittest.TestCase):
    def test_binary_sym_and_equ_tabs(self) -> None:
        raw = _sym_bin([("zeta", 0x06B000, 0), ("alpha", 0x001000, 0), ("longname", 0x001234, 1)])
        syms = cf.parse_sym_binary(raw)
        self.assertEqual(syms, [("zeta", 0x06B000), ("alpha", 0x001000), ("longname", 0x001234)])
        self.assertEqual(
            cf.format_equ(syms),
            "alpha\t\tequ\t$001000\r\nlongname\tequ\t$001234\r\nzeta\t\tequ\t$06b000\r\n",
        )
        self.assertEqual(cf.format_equ([("tbl", 0x062900)], add_offset=0x200000), "tbl\t\tequ\t$262900\r\n")
        self.assertEqual(cf.format_equ([("tbl", 0x062900)], offset_expr="$200000"), "tbl\t\tequ\t$062900+$200000\r\n")
        self.assertEqual(cf.parse_sym_binary(b"\xe0\xff"), [])
        with self.assertRaises(ValueError):
            cf.parse_sym_binary(b"\xe0short\xff")

    def test_equ_offset_validation(self) -> None:
        with self.assertRaises(ValueError):
            cf.format_equ([("a", 0x100)], add_offset=0x10, offset_expr="$200")
        with self.assertRaises(ValueError):
            cf.format_equ([("a", 0x100)], offset_expr="  ")
        with self.assertRaises(ValueError):
            cf.format_equ([("a", 0x100)], add_offset=-0x200)

    def test_evt_and_ctrl_z(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            b = Path(tmp) / "A.SYM"
            t = Path(tmp) / "B.SYM"
            o1 = Path(tmp) / "O1.EVT"
            o2 = Path(tmp) / "O2.EVT"
            b.write_bytes(_sym_bin([("b", 0x0200, 0), ("a", 0x1000, 0)]))
            t.write_text(" b 0000200h\r\n a 0001000h\r\n\x1a\r\nJUNK\r\n", encoding="ascii")
            self.assertEqual(cf.sym_to_evt(b, o1), 2)
            self.assertEqual(cf.sym_to_evt(t, o2), 2)
            self.assertEqual(o1.read_bytes(), b" a 0001000h\r\n b 0000200h\r\n")
            self.assertEqual(o2.read_bytes(), b" a 0001000h\r\n b 0000200h\r\n")

    def test_ihex_and_hhh(self) -> None:
        payload = bytes(range(10))
        text = "\r\n".join(
            [
                _ihex(0x0000, 0x04, b"\x00\x01"),
                _ihex(0x0100, 0x00, payload),
                _ihex(0x0000, 0x03, b"\x00\x01\x01\x00"),
                _ihex(0x0000, 0x05, b"\x00\x01\x01\x00"),
                ":00000001FF\x1aTRAILING",
                "GARBAGE",
            ]
        )
        self.assertEqual(cf.parse_ihex(text), (0x10100, payload))
        self.assertEqual(
            cf.parse_ihex("\n".join([_ihex(0x0000, 0x02, b"\x10\x00"), _ihex(0x0010, 0x00, b"\xAA\xBB"), ":00000001FF"])),
            (0x10010, b"\xAA\xBB"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            hx = Path(tmp) / "S.HEX"
            hhh = Path(tmp) / "S.HHH"
            hx.write_bytes((text + "\r\n\x1a\xff").encode("latin1"))
            self.assertEqual(cf.hex_to_hhh(hx, hhh, label="tbl"), (0x10100, 10))
            self.assertEqual(
                hhh.read_bytes(),
                b"tbl:\r\n\tdc.b\t$000,$001,$002,$003,$004,$005,$006,$007\r\n\tdc.b\t$008,$009\r\n",
            )

        bad = _ihex(0x0000, 0x00, b"\xAA\xBB")[:-1] + "0"
        for sample in (bad + "\n:00000001FF\n", _ihex(0x0000, 0x00, b"\x01") + "\n", _ihex(0x0000, 0x04, b"\x00\x01") + "\n", _ihex(0x0000, 0x05, b"\x01\x02") + "\n:00000001FF\n"):
            with self.assertRaises(ValueError):
                cf.parse_ihex(sample)


if __name__ == "__main__":
    unittest.main()
