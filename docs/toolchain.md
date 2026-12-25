# 2500 A.D. 68000 toolchain notes

Notes on the MS-DOS 2500 A.D. 68000 cross-assembler, linker, and companion Sega utilities found in 1990s Mega Drive development trees.

## Binaries

| Tool | Size | Notes |
| --- | --- | --- |
| `X68K.EXE` / `M68K.EXE` | 65,076 bytes | 16-bit DOS MZ executables. In the inspected archive, both files are byte-for-byte identical. |
| `L68K.EXE` | 40,028 bytes | 2500 A.D. Linker v4.05a (1985). Writes Motorola S28, `.MAP`, and binary `.SYM`. |
| `LIB.EXE` | 24,287 bytes | 2500 A.D. library archiver. |

These are text-mode DOS CLI tools, so they run under `dmsc/emu2` on Apple Silicon macOS and Linux without DOSBox or SDL.

## Linker invocations

Response file:

```text
L68K.EXE path\to\project.lnk
```

A `.LNK` file alternates object paths and section offsets (`_` for continuation/default), followed by a blank line, output base name, library (`_`), and flags (`s` for `.SYM`, `d` for `.MAP`, or `sd`). Some archival `L68.BAT` wrappers fail; invoke `L68K.EXE` directly.

Direct command line:

```text
L68K.EXE -c MODULE -s
```

Links `MODULE.OBJ` to `MODULE.S28` and `MODULE.SYM` with no `.MAP`.

## Observed quirks

- `X68K.EXE` appends `.asm` to bare module names. Pass `.s` explicitly for song/data files with that extension (`X68K -q SONG.s`).
- `X68K.EXE` writes directly to its output `.obj` without shared temp files in cwd, so independent modules can assemble in parallel `emu2` processes.
- Amiga/Unix-ported trees sometimes `include` filenames longer than 8.3 while the files on disk are truncated to 8.3. MS-DOS silently truncates open paths to 8.3; `emu2` prior to 8.3 fallback does not. Normalize those include paths in a staging copy if using an unpatched `emu2`.
- Archival `.LNK`, `.MBN`, `.SYM`/`.EVT`, `.HEX`, and `.S28` text files frequently end with Ctrl-Z (`0x1A`). Parsers here stop at `0x1A`.
- Archival `2500AD.DOC` notes mention three bugs in the original tools: over ~1,000 `EXTERN`s can corrupt external addresses silently; over ~221 4-character labels can abort with `NOT ENOUGH MEMORY`; putting `EXTERN`/`SET`/`GLOBAL` between a local label and a branch referencing it breaks lookup.
- Amiga `hx68` source often relies on automatic branch/operand-size adjustments that 2500 A.D. rejects.

## Binary `.SYM` format (L68K.EXE v4.05a)

Length is always `2 + 38 * N`:

- Byte `0`: `0xE0`
- `N` records of 38 bytes:
  - Bytes `0..31`: null-padded ASCII name (truncated to 32 bytes)
  - Bytes `32..35`: 32-bit big-endian address
  - Bytes `36..37`: 16-bit big-endian section index
- Last byte: `0xFF`

## `CF.EXE` modes

- `-eb <in.sym> <out.equ>`: binary `.SYM` or ZAX text to sorted CRLF 68000 `EQU` lines. Names under 8 chars use two tabs before `equ`; 8+ chars use one tab. `--add-offset` adds numerically; `--offset-expr` appends a literal suffix (e.g. `+$200000`). The two flags are mutually exclusive.
- `-zb <in.sym> <out.evt>`: binary `.SYM` or ZAX text to sorted ZAX ERX-318 ICE event lines (` <name> <7-hex>h\r\n`).
- `-d <in.hex> <out.hhh>`: Intel HEX to `<label>:\r\n` (`--label`, default `label`) followed by 8 bytes per line as `$0xx` (3-digit zero-prefixed lowercase hex).

## `MAKBIN.EXE` v0.1 `.MBN` format

```text
@NAME    out.bin
@INFO    out.inf
@OFFSET  EC000
@SIZE    14000
#PART1.BIN  EC000  ECFFF
#PART2.BIN  ED000  EFFFF
```

All numbers are hex. Unused gaps are filled with `0x00`. Errors match the original messages: `SIZE OVER` (outside `[OFFSET, OFFSET + SIZE)`), `LIMIT OVER` (exceeds entry `END`), `OVER LAP` (overlapping ranges). `--base-dir` and `--out-dir` separate input and output directories.

## `emu2` notes

`sega2500ad run` finds `emu2` on `PATH` or at `~/.local/bin/emu2` and sets `EMU2_DRIVE_<X>`, `EMU2_DEFAULT_DRIVE`, and `EMU2_CWD` from `--drive`, `--default-drive`, and `--dos-cwd`.
