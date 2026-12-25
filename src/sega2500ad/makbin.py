"""Replacement for Sega of America's MAKBIN.EXE v0.1 bank packer (.MBN)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BankEntry:
    filename: str
    start: int
    end: int


@dataclass(frozen=True)
class BankManifest:
    name: str
    info: str | None
    offset: int
    size: int
    entries: list[BankEntry]


def _hex(token: str, lineno: int) -> int:
    val = int(token, 16)
    if val < 0:
        raise ValueError(f"line {lineno}: negative hex value {token!r}")
    return val


def parse_manifest(text: str) -> BankManifest:
    name: str | None = None
    info: str | None = None
    offset: int | None = None
    size: int | None = None
    entries: list[BankEntry] = []

    for lineno, raw in enumerate(text.splitlines(), 1):
        stop = "\x1a" in raw
        line = raw.split("\x1a", 1)[0].strip() if stop else raw.strip()
        if line:
            parts = line.split()
            tag = parts[0].upper()
            if tag in ("@NAME", "@INFO", "@OFFSET", "@SIZE"):
                if len(parts) != 2:
                    raise ValueError(f"line {lineno}: {tag} expects 1 argument")
                if tag == "@NAME":
                    if name is not None:
                        raise ValueError(f"line {lineno}: duplicate @NAME")
                    name = parts[1]
                elif tag == "@INFO":
                    if info is not None:
                        raise ValueError(f"line {lineno}: duplicate @INFO")
                    info = parts[1]
                elif tag == "@OFFSET":
                    if offset is not None:
                        raise ValueError(f"line {lineno}: duplicate @OFFSET")
                    offset = _hex(parts[1], lineno)
                else:
                    if size is not None:
                        raise ValueError(f"line {lineno}: duplicate @SIZE")
                    size = _hex(parts[1], lineno)
            elif parts[0].startswith("#"):
                fname = parts[0][1:]
                if not fname or len(parts) != 3:
                    raise ValueError(f"line {lineno}: expected '#FILE START END'")
                start, end = _hex(parts[1], lineno), _hex(parts[2], lineno)
                if end < start:
                    raise ValueError(f"line {lineno}: end {end:#x} precedes start {start:#x}")
                entries.append(BankEntry(fname, start, end))
            else:
                raise ValueError(f"line {lineno}: unknown directive {parts[0]!r}")
        if stop:
            break

    if name is None or offset is None or size is None:
        raise ValueError("manifest requires @NAME, @OFFSET, and @SIZE")
    return BankManifest(name, info, offset, size, entries)


def _ensure_within(root: Path, raw_name: str, label: str, *, resolve_ci: bool = False) -> Path:
    norm = raw_name.replace("\\", "/")
    if norm.startswith("/") or (len(norm) >= 2 and norm[0].isalpha() and norm[1] == ":"):
        raise ValueError(f"{label} must be a relative path: {raw_name!r}")
    root_resolved = root.resolve()
    candidate = _resolve(root_resolved, norm) if resolve_ci else (root_resolved / norm)
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(f"{label} escapes directory {root_resolved}: {raw_name!r}") from exc
    return resolved


def _resolve(base_dir: Path, filename: str) -> Path:
    parts = [p for p in filename.replace("\\", "/").split("/") if p]
    cur = base_dir
    for i, part in enumerate(parts):
        exact = cur / part
        if exact.exists():
            cur = exact
            continue
        if not cur.is_dir():
            return cur / Path(*parts[i:])
        match = next((c for c in cur.iterdir() if c.name.lower() == part.lower()), None)
        if match is None:
            return exact
        cur = match
    return cur


def _format_info(m: BankManifest, placed: list[tuple[str, int, int]]) -> str:
    lines = [
        "################ ADDRESS INFORMATION ###############\r\n",
        " FileName           StartAddress           SIZE\r\n",
    ]
    for fname, start, length in placed:
        lines.append(f"{fname:<22s}0x{start:09x}           0x{length:x}({length})\r\n")
    lines.append("############# FREE ADDRESS INFORMATION #############\r\n")
    lines.append("StartAddress- EndAddress                   SIZE\r\n")

    bank_end = m.offset + m.size
    cursor = m.offset
    for _, start, length in sorted(placed, key=lambda x: x[1]):
        if start > cursor:
            gap = start - cursor
            lines.append(f"  0x{cursor:09x} - 0x{start - 1:09x}            0x{gap:x}({gap}) byte(s)\r\n")
        cursor = max(cursor, start + length)
    if cursor < bank_end:
        gap = bank_end - cursor
        lines.append(f"  0x{cursor:09x} - 0x{bank_end - 1:09x}            0x{gap:x}({gap}) byte(s)\r\n")
    return "".join(lines)


def pack_bank(
    manifest_path: str | Path,
    *,
    base_dir: str | Path | None = None,
    out_dir: str | Path | None = None,
    fill: int = 0x00,
) -> tuple[bytes, str, Path, Path | None]:
    if not (0 <= fill <= 0xFF):
        raise ValueError("fill byte must be 0..255")
    mpath = Path(manifest_path)
    src = Path(base_dir) if base_dir is not None else mpath.parent
    dst = Path(out_dir) if out_dir is not None else src

    m = parse_manifest(mpath.read_text(encoding="ascii", errors="replace"))
    bank_end = m.offset + m.size
    buf = bytearray([fill]) * m.size
    occupied: list[tuple[int, int, str]] = []
    placed: list[tuple[str, int, int]] = []

    for e in m.entries:
        fpath = _ensure_within(src, e.filename, f"input [{e.filename}]", resolve_ci=True)
        if not fpath.is_file():
            raise FileNotFoundError(f"missing input [{e.filename}] in {src}")
        data = fpath.read_bytes()
        end = e.start + len(data)
        if e.start < m.offset or end > bank_end:
            raise ValueError(f"SIZE OVER Error at [{e.filename}].")
        if end > e.end + 1:
            raise ValueError(f"LIMIT OVER Error at [{e.filename}].")
        for o_start, o_end, o_name in occupied:
            if e.start < o_end and o_start < end:
                raise ValueError(f"OVER LAP Error at [{o_name}] and [{e.filename}].")
        rel = e.start - m.offset
        buf[rel : rel + len(data)] = data
        occupied.append((e.start, end, e.filename))
        placed.append((e.filename, e.start, len(data)))

    info = _format_info(m, placed)
    dst.mkdir(parents=True, exist_ok=True)
    out_bin = _ensure_within(dst, m.name, "@NAME")
    out_bin.parent.mkdir(parents=True, exist_ok=True)
    out_bin.write_bytes(buf)
    out_info = None
    if m.info is not None:
        out_info = _ensure_within(dst, m.info, "@INFO")
        out_info.parent.mkdir(parents=True, exist_ok=True)
        out_info.write_bytes(info.encode("utf-8"))
    return bytes(buf), info, out_bin, out_info
