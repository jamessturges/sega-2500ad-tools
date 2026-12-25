"""CLI entrypoint for sega2500ad."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import cf, emu2, makbin, srec


def _parse_hex(value: str) -> int:
    s = value.strip()
    if s.startswith("$"):
        s = "0x" + s[1:]
    return int(s, 16)


def _split_overlay(spec: str) -> tuple[Path, int]:
    p = Path(spec)
    if p.exists() or "@" not in spec:
        return p, 0
    path_s, off_s = spec.rsplit("@", 1)
    return Path(path_s), int(off_s, 0)


class _OrderedOverlay(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):  # type: ignore[override]
        items = list(getattr(namespace, self.dest, None) or [])
        items.append(("srec" if option_string == "--srec" else "bin", values))
        setattr(namespace, self.dest, items)


def _cmd_cf(args: argparse.Namespace) -> int:
    if args.mode == "-eb":
        if args.label is not None:
            raise ValueError("--label is only valid with -d")
        offset = _parse_hex(args.add_offset) if args.add_offset else 0
        n = cf.sym_to_equ(args.input, args.output, add_offset=offset, offset_expr=args.offset_expr)
        print(f"wrote {n} symbol(s) -> {args.output}")
    elif args.mode == "-zb":
        if args.add_offset is not None or args.offset_expr is not None or args.label is not None:
            raise ValueError("-zb does not accept --add-offset, --offset-expr, or --label")
        n = cf.sym_to_evt(args.input, args.output)
        print(f"wrote {n} symbol(s) -> {args.output}")
    else:
        if args.add_offset is not None or args.offset_expr is not None:
            raise ValueError("-d does not accept --add-offset or --offset-expr")
        start, length = cf.hex_to_hhh(args.input, args.output, label=args.label or "label")
        print(f"wrote {length} byte(s) (origin {start:#x}) -> {args.output}")
    return 0


def _cmd_srec_info(args: argparse.Namespace) -> int:
    lo, hi, count, total = srec.srec_bounds(args.input)
    print(f"{args.input}: {lo:#x}..{hi:#x} ({count} records, {total} bytes)")
    return 0


def _cmd_srec_merge(args: argparse.Namespace) -> int:
    overlays: list[srec.Overlay] = []
    for kind, spec in args.overlays or []:
        path, addr = _split_overlay(spec)
        overlays.append(srec.SRecOverlay(path, addr) if kind == "srec" else srec.BinaryOverlay(path, addr))
    rom = srec.assemble_rom(int(args.size, 0), overlays, fill=int(args.fill, 0))
    if args.fix_checksum:
        rom = srec.patch_md_checksum(rom)
    Path(args.output).write_bytes(rom)
    hdr, calc = srec.md_checksum(rom) if len(rom) >= srec.MD_CHECKSUM_START and len(rom) % 2 == 0 else (0, 0)
    print(f"{args.output}: {len(rom)} bytes chk={hdr:#06x}/{calc:#06x} sha1={srec.sha1_hex(rom)}")
    return 0


def _cmd_srec_checksum(args: argparse.Namespace) -> int:
    rom = Path(args.input).read_bytes()
    hdr, calc = srec.md_checksum(rom)
    ok = hdr == calc
    print(f"{args.input}: header={hdr:#06x} computed={calc:#06x} {'OK' if ok else 'MISMATCH'} sha1={srec.sha1_hex(rom)}")
    if args.fix:
        out = Path(args.output or args.input)
        out.write_bytes(srec.patch_md_checksum(rom))
        print(f"patched {calc:#06x} -> {out}")
        return 0
    return 0 if ok else 1


def _cmd_srec_split_eo(args: argparse.Namespace) -> int:
    rom = Path(args.input).read_bytes()
    even, odd = srec.split_even_odd(rom)
    Path(args.even).write_bytes(even)
    Path(args.odd).write_bytes(odd)
    print(f"even={args.even} ({len(even)}) odd={args.odd} ({len(odd)})")
    return 0


def _cmd_srec_diff(args: argparse.Namespace) -> int:
    rep = srec.diff_bytes(Path(args.actual).read_bytes(), Path(args.expected).read_bytes())
    if rep.exact_match:
        print(f"EXACT MATCH ({rep.actual_len} bytes, sha1={rep.actual_sha1})")
        return 0
    print(f"DIFF: {rep.diff_count} byte(s) ({rep.first_diff:#x}..{rep.last_diff:#x})")
    return 1


def _cmd_makbin(args: argparse.Namespace) -> int:
    buf, _, out_bin, out_info = makbin.pack_bank(args.manifest, base_dir=args.base_dir, out_dir=args.out_dir)
    tail = f" info={out_info}" if out_info else ""
    print(f"{out_bin}: {len(buf)} bytes sha1={srec.sha1_hex(buf)}{tail}")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    drives: dict[str, Path] = {}
    for spec in args.drive or []:
        if "=" not in spec:
            raise ValueError(f"expected --drive LETTER=PATH, got {spec!r}")
        letter, host_path = spec.split("=", 1)
        drives[letter] = Path(host_path)
    cmd = list(args.command)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        raise ValueError("no DOS executable specified")
    proc = emu2.run(
        cmd[0],
        cmd[1:],
        cwd=args.cwd,
        drives=drives,
        default_drive=args.default_drive,
        dos_cwd=args.dos_cwd,
        check=False,
    )
    if proc.stdout:
        sys.stdout.write(proc.stdout)
    if proc.stderr:
        sys.stderr.write(proc.stderr)
    return proc.returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sega2500ad")
    sub = parser.add_subparsers(dest="group", required=True)

    p_cf = sub.add_parser("cf", help="CF.EXE replacement (-eb, -zb, -d)")
    mode = p_cf.add_mutually_exclusive_group(required=True)
    mode.add_argument("-eb", dest="mode", action="store_const", const="-eb", help=".SYM -> .EQU")
    mode.add_argument("-zb", dest="mode", action="store_const", const="-zb", help=".SYM -> .EVT")
    mode.add_argument("-d", dest="mode", action="store_const", const="-d", help="Intel HEX -> .HHH")
    p_cf.add_argument("input")
    p_cf.add_argument("output")
    off = p_cf.add_mutually_exclusive_group()
    off.add_argument("--add-offset", help="hex offset added numerically (-eb)")
    off.add_argument("--offset-expr", help="literal offset suffix (-eb, e.g. '$200000')")
    p_cf.add_argument("--label", default=None, help="label name (-d, default: label)")
    p_cf.set_defaults(func=_cmd_cf)

    p_srec = sub.add_parser("srec", help="S-record and Mega Drive ROM utilities")
    ss = p_srec.add_subparsers(dest="srec_cmd", required=True)

    p = ss.add_parser("info", help="show S-record address range and byte count")
    p.add_argument("input")
    p.set_defaults(func=_cmd_srec_info)

    p = ss.add_parser("merge", help="merge S-record/binary overlays (0xFF fill by default)")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--size", required=True)
    p.add_argument("--fill", default="0xFF")
    p.add_argument("--srec", dest="overlays", action=_OrderedOverlay, metavar="PATH[@OFFSET]")
    p.add_argument("--bin", dest="overlays", action=_OrderedOverlay, metavar="PATH[@ADDR]")
    p.add_argument("--fix-checksum", action="store_true")
    p.set_defaults(func=_cmd_srec_merge)

    p = ss.add_parser("checksum", help="verify or patch Mega Drive header checksum")
    p.add_argument("input")
    p.add_argument("--fix", action="store_true")
    p.add_argument("-o", "--output")
    p.set_defaults(func=_cmd_srec_checksum)

    p = ss.add_parser("split-eo", help="split ROM into even and odd EPROM files")
    p.add_argument("input")
    p.add_argument("even")
    p.add_argument("odd")
    p.set_defaults(func=_cmd_srec_split_eo)

    p = ss.add_parser("diff", help="byte-diff two binary files")
    p.add_argument("actual")
    p.add_argument("expected")
    p.set_defaults(func=_cmd_srec_diff)

    p_mb = sub.add_parser("makbin", help="MAKBIN.EXE v0.1 replacement (.MBN)")
    p_mb.add_argument("manifest")
    p_mb.add_argument("--base-dir")
    p_mb.add_argument("--out-dir")
    p_mb.set_defaults(func=_cmd_makbin)

    p_run = sub.add_parser("run", help="run a 16-bit DOS tool via emu2")
    p_run.add_argument("--drive", action="append", metavar="LETTER=PATH")
    p_run.add_argument("--default-drive")
    p_run.add_argument("--dos-cwd")
    p_run.add_argument("--cwd")
    p_run.add_argument("command", nargs=argparse.REMAINDER)
    p_run.set_defaults(func=_cmd_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (ValueError, RuntimeError, OSError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
