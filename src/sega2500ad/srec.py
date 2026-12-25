"""Motorola S-record parser and Mega Drive ROM helpers."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Union

_ADDR_BYTES = {"1": 2, "2": 3, "3": 4}
_TERM_COUNTS = {"9": 3, "8": 4, "7": 5}
MD_CHECKSUM_OFFSET = 0x18E
MD_CHECKSUM_START = 0x200


@dataclass(frozen=True)
class SRecOverlay:
    path: Path
    addr_offset: int = 0


@dataclass(frozen=True)
class BinaryOverlay:
    path: Path
    dst_addr: int = 0
    src_offset: int = 0
    length: int | None = None


@dataclass(frozen=True)
class BytesOverlay:
    data: bytes
    dst_addr: int = 0


Overlay = Union[SRecOverlay, BinaryOverlay, BytesOverlay]


def parse_srec(path: str | Path) -> list[tuple[int, bytes]]:
    segments: list[tuple[int, bytes]] = []
    text = Path(path).read_text(encoding="ascii", errors="replace")

    for lineno, raw_line in enumerate(text.splitlines(), 1):
        stop = "\x1a" in raw_line
        line = raw_line.split("\x1a", 1)[0].strip() if stop else raw_line.strip()
        if line:
            if len(line) < 4 or line[0] != "S":
                raise ValueError(f"{path}:{lineno}: invalid S-record line")
            rtype = line[1]
            if rtype not in "01235789":
                raise ValueError(f"{path}:{lineno}: unsupported record type S{rtype}")
            hex_part = line[2:]
            if any(ch.isspace() for ch in hex_part):
                raise ValueError(f"{path}:{lineno}: whitespace inside S-record")
            raw = bytes.fromhex(hex_part)
            count = raw[0]
            if len(raw) != count + 1:
                raise ValueError(f"{path}:{lineno}: byte count mismatch")
            if (sum(raw) & 0xFF) != 0xFF:
                raise ValueError(f"{path}:{lineno}: bad S-record checksum")

            if rtype in _ADDR_BYTES:
                alen = _ADDR_BYTES[rtype]
                if count < alen + 1:
                    raise ValueError(f"{path}:{lineno}: truncated S{rtype} record")
                addr = int.from_bytes(raw[1 : 1 + alen], "big")
                segments.append((addr, raw[1 + alen : -1]))
            elif rtype == "0" and count < 3:
                raise ValueError(f"{path}:{lineno}: truncated S0 record")
            elif rtype == "5" and count != 3:
                raise ValueError(f"{path}:{lineno}: invalid S5 byte count ({count})")
            elif rtype in _TERM_COUNTS and count != _TERM_COUNTS[rtype]:
                raise ValueError(f"{path}:{lineno}: invalid S{rtype} byte count ({count})")
        if stop:
            break

    return segments


def srec_bounds(path: str | Path) -> tuple[int, int, int, int]:
    """Return (min_addr, max_addr_exclusive, record_count, total_bytes)."""
    segs = parse_srec(path)
    if not segs:
        return (0, 0, 0, 0)
    return (
        min(a for a, _ in segs),
        max(a + len(d) for a, d in segs),
        len(segs),
        sum(len(d) for _, d in segs),
    )


def _write_slice(buf: bytearray, dst: int, data: bytes, label: str, strict: bool) -> None:
    if not data:
        return
    if dst < 0 or dst + len(data) > len(buf):
        if strict:
            raise ValueError(f"{label} range {dst:#x}..{dst + len(data):#x} exceeds size {len(buf):#x}")
        src_start = max(0, -dst)
        dst_start = max(0, dst)
        n = min(len(data) - src_start, len(buf) - dst_start)
        if n > 0:
            buf[dst_start : dst_start + n] = data[src_start : src_start + n]
        return
    buf[dst : dst + len(data)] = data


def assemble_rom(
    size: int,
    overlays: list[Overlay],
    *,
    fill: int = 0xFF,
    strict_bounds: bool = True,
) -> bytes:
    """Build a fixed-size ROM image; defaults to 0xFF fill (erased EPROM)."""
    if size < 0:
        raise ValueError("ROM size must be non-negative")
    if not (0 <= fill <= 0xFF):
        raise ValueError("fill byte must be 0..255")

    buf = bytearray([fill]) * size
    for ov in overlays:
        if isinstance(ov, SRecOverlay):
            for addr, payload in parse_srec(ov.path):
                _write_slice(buf, addr + ov.addr_offset, payload, str(ov.path), strict_bounds)
        elif isinstance(ov, BinaryOverlay):
            if ov.src_offset < 0 or (ov.length is not None and ov.length < 0):
                raise ValueError(f"negative slice bounds for {ov.path}")
            data = ov.path.read_bytes()
            end = None if ov.length is None else ov.src_offset + ov.length
            _write_slice(buf, ov.dst_addr, data[ov.src_offset : end], str(ov.path), strict_bounds)
        elif isinstance(ov, BytesOverlay):
            _write_slice(buf, ov.dst_addr, ov.data, "<bytes>", strict_bounds)
        else:
            raise TypeError(f"unsupported overlay type: {type(ov)!r}")
    return bytes(buf)


def md_checksum(rom: bytes) -> tuple[int, int]:
    """Return (header_checksum, computed_checksum) for a Mega Drive ROM."""
    if len(rom) < MD_CHECKSUM_START:
        raise ValueError(f"ROM too short for header checksum ({len(rom)} bytes)")
    if len(rom) % 2:
        raise ValueError(f"ROM length must be even ({len(rom)} bytes)")
    header = int.from_bytes(rom[MD_CHECKSUM_OFFSET : MD_CHECKSUM_OFFSET + 2], "big")
    calc = sum(int.from_bytes(rom[i : i + 2], "big") for i in range(MD_CHECKSUM_START, len(rom), 2)) & 0xFFFF
    return header, calc


def patch_md_checksum(rom: bytes) -> bytes:
    _, calc = md_checksum(rom)
    buf = bytearray(rom)
    buf[MD_CHECKSUM_OFFSET : MD_CHECKSUM_OFFSET + 2] = calc.to_bytes(2, "big")
    return bytes(buf)


def split_even_odd(rom: bytes) -> tuple[bytes, bytes]:
    if len(rom) % 2:
        raise ValueError(f"ROM length must be even ({len(rom)} bytes)")
    return rom[0::2], rom[1::2]


def merge_even_odd(even: bytes, odd: bytes) -> bytes:
    if len(even) != len(odd):
        raise ValueError(f"even/odd length mismatch ({len(even)} vs {len(odd)})")
    out = bytearray(len(even) * 2)
    out[0::2] = even
    out[1::2] = odd
    return bytes(out)


def sha1_hex(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


@dataclass(frozen=True)
class DiffReport:
    diff_count: int
    first_diff: int | None
    last_diff: int | None
    actual_len: int
    expected_len: int
    actual_sha1: str
    expected_sha1: str

    @property
    def exact_match(self) -> bool:
        return self.diff_count == 0 and self.actual_len == self.expected_len


def diff_bytes(actual: bytes, expected: bytes) -> DiffReport:
    shared = min(len(actual), len(expected))
    first = last = None
    count = 0
    for i in range(shared):
        if actual[i] != expected[i]:
            if first is None:
                first = i
            last = i
            count += 1
    if len(actual) != len(expected):
        count += abs(len(actual) - len(expected))
        if first is None:
            first = shared
        last = max(len(actual), len(expected)) - 1
    return DiffReport(count, first, last, len(actual), len(expected), sha1_hex(actual), sha1_hex(expected))
