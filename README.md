# sega-2500ad-tools

[![CI](https://github.com/jamessturges/sega-2500ad-tools/actions/workflows/ci.yml/badge.svg)](https://github.com/jamessturges/sega-2500ad-tools/actions/workflows/ci.yml)

Python replacements for a few missing or DOS-only helper tools used in 1990s 2500 A.D. 68000 / Sega Mega Drive (Genesis) build trees, plus a thin wrapper for running `X68K.EXE`, `M68K.EXE`, and `L68K.EXE` under `dmsc/emu2` on macOS and Linux. Bring your own toolchain binaries and source archives.

## Commands

- `sega2500ad cf -eb|-zb|-d` replaces `CF.EXE`: converts `L68K.EXE` v4.05a binary `.SYM` files (or ZAX text symbol files) to `.EQU` or ZAX ERX-318 `.EVT`, and converts Intel HEX to 68000 `dc.b` `.HHH` tables.
- `sega2500ad makbin` replaces `MAKBIN.EXE` v0.1: packs `.MBN` bank manifests with `0x00` fill, checks `LIMIT OVER` / `OVER LAP` / `SIZE OVER`, and emits `.INF` reports.
- `sega2500ad srec` inspects Motorola `.S28` S-records, merges overlays with `0xFF` erased-EPROM fill (avoiding the `0x00`-fill checksum mismatch), checks/patches Mega Drive header checksums at `0x18E`, splits even/odd EPROM halves (like `EVENODD.EXE`), and diffs binaries.
- `sega2500ad run` runs a 16-bit DOS command-line tool via `emu2` with drive mapping.

Format notes are in [docs/toolchain.md](docs/toolchain.md) and [docs/rom-assembly.md](docs/rom-assembly.md). Build notes and verified hashes for Sonic the Hedgehog, Sonic the Hedgehog 2, Dr. Robotnik's Mean Bean Machine, and Sonic Compilation are in [docs/examples.md](docs/examples.md).

## Install

Requires Python 3.9+ (stdlib only). Editable installs need `pip>=21.3` and `setuptools>=64.0`.

```bash
pip install -e .
```

Without installing:

```bash
PYTHONPATH=src python3 -m sega2500ad --help
```

To run `X68K.EXE` / `M68K.EXE` / `L68K.EXE` natively on Apple Silicon or Linux, build `dmsc/emu2` at the tested commit:

```bash
git clone https://github.com/dmsc/emu2.git
cd emu2 && git checkout 9d8698d06e67359bc8b230c2d19d5b1503e60819
make
mkdir -p ~/.local/bin && cp emu2 ~/.local/bin/emu2
```

## Examples

```bash
sega2500ad cf -eb TBL.SYM TBL.EQU
sega2500ad cf -eb DATA.SYM DATA.EQU --offset-expr '$200000'
sega2500ad cf -zb MOD.SYM MOD.EVT
sega2500ad cf -d DRIVER.HEX DRIVER.HHH --label drv_data

sega2500ad makbin SOUND.MBN --base-dir ./sound --out-dir ./build

sega2500ad srec info CODE.S28
sega2500ad srec merge -o out.gen --size 0x80000 --bin BASE.BIN@0x0 --srec CODE.S28
sega2500ad srec checksum out.gen
sega2500ad srec diff out.gen ref.gen

sega2500ad run --drive H=./obj -- /path/to/X68K.EXE -q MAIN H:MAIN
```

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## License

[MIT](LICENSE)
