"""Replacement for Sega's CF.EXE symbol and Intel HEX converter (-eb, -zb, -d)."""

from __future__ import annotations

import re
import struct
from pathlib import Path

_ZAX_RE = re.compile(r"^\s*([A-Za-z_.$?][A-Za-z0-9_.$?]*)\s+([0-9A-Fa-f]+)[hH]?\s*$")
_SYM_RECORD_SIZE = 38


def _strip_ctrl_z(raw_line: str) -> tuple[str, bool]:
    if "\x1a" in raw_line:
        return raw_line.split("\x1a", 1)[0].strip(), True
    return raw_line.strip(), False


def parse_sym_binary(data: bytes) -> list[tuple[str, int]]:
    # L68K.EXE v4.05a format: 0xE0, N * (32B ASCII name, >I addr, >H section), 0xFF.
    if len(data) < 2 or data[0] != 0xE0 or data[-1] != 0xFF:
        raise ValueError("not a 2500 A.D. binary .SYM file (expected 0xE0..0xFF)")
    body = data[1:-1]
    if len(body) % _SYM_RECORD_SIZE:
        raise ValueError(f"invalid .SYM body length {len(body)} (not a multiple of 38)")

    symbols: list[tuple[str, int]] = []
    for off in range(0, len(body), _SYM_RECORD_SIZE):
        rec = body[off : off + _SYM_RECORD_SIZE]
        name = rec[:32].split(b"\x00", 1)[0].decode("ascii")
        addr, _section = struct.unpack(">IH", rec[32:38])
        symbols.append((name, addr))
    return symbols


def parse_sym_text(text: str) -> list[tuple[str, int]]:
    symbols: list[tuple[str, int]] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line, eof = _strip_ctrl_z(raw)
        if line:
            m = _ZAX_RE.match(line)
            if not m:
                raise ValueError(f"malformed symbol line {lineno}: {raw!r}")
            symbols.append((m.group(1), int(m.group(2), 16)))
        if eof:
            break
    return symbols


def load_symbols(path: str | Path) -> list[tuple[str, int]]:
    data = Path(path).read_bytes()
    if len(data) >= 2 and data[0] == 0xE0 and data[-1] == 0xFF:
        return parse_sym_binary(data)
    text = data.split(b"\x1a", 1)[0].decode("ascii")
    return parse_sym_text(text)


def format_equ(
    symbols: list[tuple[str, int]],
    *,
    add_offset: int = 0,
    offset_expr: str | None = None,
) -> str:
    if offset_expr is not None:
        if add_offset:
            raise ValueError("cannot combine add_offset and offset_expr")
        if not offset_expr.strip():
            raise ValueError("offset_expr must not be empty")

    lines: list[str] = []
    for name, addr in sorted(symbols, key=lambda s: s[0]):
        tabs = "\t\t" if len(name) < 8 else "\t"
        if offset_expr is not None:
            val = f"${addr:06x}+{offset_expr}"
        else:
            adjusted = addr + add_offset
            if adjusted < 0:
                raise ValueError(f"negative adjusted address for {name!r}: {adjusted}")
            val = f"${adjusted:06x}"
        lines.append(f"{name}{tabs}equ\t{val}\r\n")
    return "".join(lines)


def format_evt(symbols: list[tuple[str, int]]) -> str:
    return "".join(f" {name} {addr:07x}h\r\n" for name, addr in sorted(symbols, key=lambda s: s[0]))


def sym_to_equ(
    in_path: str | Path,
    out_path: str | Path,
    *,
    add_offset: int = 0,
    offset_expr: str | None = None,
) -> int:
    symbols = load_symbols(in_path)
    Path(out_path).write_bytes(
        format_equ(symbols, add_offset=add_offset, offset_expr=offset_expr).encode("ascii")
    )
    return len(symbols)


def sym_to_evt(in_path: str | Path, out_path: str | Path) -> int:
    symbols = load_symbols(in_path)
    Path(out_path).write_bytes(format_evt(symbols).encode("ascii"))
    return len(symbols)


def parse_ihex(text: str) -> tuple[int, bytes]:
    """Parse Intel HEX into (start_addr, bytes), filling gaps with 0x00."""
    memory: dict[int, int] = {}
    base = 0
    saw_eof = False

    for lineno, raw_line in enumerate(text.splitlines(), 1):
        line, stop = _strip_ctrl_z(raw_line)
        if line:
            if not line.startswith(":") or len(line) < 11 or (len(line) - 1) % 2:
                raise ValueError(f"invalid Intel HEX line {lineno}")
            raw = bytes.fromhex(line[1:])
            count = raw[0]
            if len(raw) != count + 5:
                raise ValueError(f"Intel HEX line {lineno}: length mismatch")
            if sum(raw) & 0xFF:
                raise ValueError(f"Intel HEX line {lineno}: bad checksum")

            off = (raw[1] << 8) | raw[2]
            rtype = raw[3]
            payload = raw[4 : 4 + count]

            if rtype == 0x00:
                for i, b in enumerate(payload):
                    memory[base + off + i] = b
            elif rtype == 0x01:
                saw_eof = True
                break
            elif rtype in (0x02, 0x04):
                if count != 2:
                    raise ValueError(f"Intel HEX line {lineno}: type {rtype:02x} expects 2 bytes")
                shift = 4 if rtype == 0x02 else 16
                base = int.from_bytes(payload, "big") << shift
            elif rtype in (0x03, 0x05):
                if count != 4:
                    raise ValueError(f"Intel HEX line {lineno}: type {rtype:02x} expects 4 bytes")
            else:
                raise ValueError(f"unsupported Intel HEX record type {rtype:02x} on line {lineno}")
        if stop:
            break

    if not saw_eof and (memory or base):
        raise ValueError("Intel HEX input missing EOF record")
    if not memory:
        return 0, b""

    start, end = min(memory), max(memory)
    return start, bytes(memory.get(a, 0x00) for a in range(start, end + 1))


def format_hhh(data: bytes, *, label: str = "label", width: int = 8) -> str:
    if width <= 0:
        raise ValueError("width must be positive")
    lines = [f"{label}:\r\n"]
    for i in range(0, len(data), width):
        row = ",".join(f"$0{b:02x}" for b in data[i : i + width])
        lines.append(f"\tdc.b\t{row}\r\n")
    return "".join(lines)


def hex_to_hhh(in_path: str | Path, out_path: str | Path, *, label: str = "label") -> tuple[int, int]:
    text = Path(in_path).read_bytes().split(b"\x1a", 1)[0].decode("ascii")
    start, data = parse_ihex(text)
    Path(out_path).write_bytes(format_hhh(data, label=label).encode("ascii"))
    return start, len(data)
