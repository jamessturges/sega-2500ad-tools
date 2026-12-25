# Archival build notes

Build recipes and verified output hashes using your own local copy of the December 2026 Mega Drive source archive released by Hidden Palace and DevStash (no source, assets, or ROMs are included here). Copy each target directory to a staging folder and strip prebuilt `.OBJ`, `.S28`, `.SYM`, `.MAP`, and `.LST` files so the original archive stays untouched.

Use the archive's `SONIC3in1/MC68K/{X68K,L68K}.EXE` binaries via `sega2500ad run` (or `emu2` directly).

## Sonic the Hedgehog (JPN REV01, 512 KB)

Sources: `SONIC1/JPN/` and `SONIC1/SND/`.

1. Assemble `DATA/DATA0..6` to `DATA/obj/data0..6`, link `DATA/data.lnk`, and generate `DATA/DATA.EQU`:
   ```bash
   sega2500ad cf -eb DATA/data.sym DATA/DATA.EQU
   ```
2. Assemble `tbl` and `acttbl`, link each with `L68K.EXE -c <mod> -s`, then run:
   ```bash
   sega2500ad cf -eb tbl.sym TBL.EQU
   sega2500ad cf -eb acttbl.sym ACTTBL.EQU
   ```
3. Assemble `SONIC1/SND/` modules listed in `ALL.LNK` (pass `.s` explicitly for song and SE files, since `X68K.EXE` defaults to `.asm`) and link `all.lnk` to `HEGBNK.S28` (`0x71990..0x79687`).
4. The remaining PCM voice block (`0x79688..0x7FFFF`) comes from `SONIC1/SND/PCM/HEGVT.HEX` (origin `0x9688`, loaded at `0x70000 + 0x9688`). `sega2500ad cf -d HEGDR.HEX` also reproduces `HEGDR.HHH` byte-for-byte.
5. Map `H:` to `obj/`, assemble the 113 code modules from `AL.LNK` plus `data\data` into `H:`, and link `al.lnk` to `obj/ac.s28`.
6. Merge with blank-EPROM `0xFF` fill (`0x00` produces wrong checksum `0xB5BA`):
   ```bash
   sega2500ad srec merge -o sonic1-jpn.gen --size 0x80000 \
     --srec obj/ac.s28 --srec DATA/data.s28 --srec tbl.s28 \
     --srec acttbl.s28 --srec snd/hegbnk.s28 --bin hegvt.bin@0x79688
   sega2500ad srec checksum sonic1-jpn.gen
   ```
   *(where `hegvt.bin` is the raw payload extracted from `HEGVT.HEX` via `sega2500ad.cf.parse_ihex`.)*
   Expected: `header=0xafc7 computed=0xafc7 OK`, SHA-1 `69e102855d4389c3fd1a8f3dc7d193f8eee5fe5b` (0 diffs vs `SONIC1/JPN/*.S28`).

## Sonic the Hedgehog 2 (REV02, SIMS 2500 A.D. port, 1 MB)

Source: `SONIC3in1/3IN1_SON/SONIC2/`.

- This tree contains 86 Amiga-era `include` directives with names longer than 8.3 (for example `zone03act.lib` for `ZONE03AC.LIB`). Either run an `emu2` build with 8.3 lookup fallback (`dmsc/emu2` PR #147) or truncate those include basenames in the staging copy when the 8.3 file exists on disk.
- Assemble all 134 modules listed in `LINK/SONIC.LNK` to `.\obj\<mod>` and link `.\LINK\SONIC.LNK` to `COM/SONIC.S28` (`0x000000..0x042A99`; 1 MB `0xFF`-filled SHA-1 `be0bd0f0cfc455ba64d4b1ab25c7dd2ad07d5bf7`, 0 diffs vs `COM/SONIC.S`).
- For a standalone ROM, overlay onto `COM/SH2_OLDA.COM` and patch the header checksum:
  ```bash
  sega2500ad srec merge -o sonic2.gen --size 0x100000 \
    --bin COM/SH2_OLDA.COM@0x0 --srec COM/SONIC.S28 --fix-checksum
  ```
- `SONIC2/SOUND/SOUND.MBN` references three missing files (`SMUNPACK.BIN`, `S2M52.COM`, `S2SE.COM`), so `SOUND.BIN` cannot be fully repacked from that directory alone.

## Dr. Robotnik's Mean Bean Machine (3-in-1 slice, 1 MB)

Source: `SONIC3in1/3IN1_SON/ROBO/`.

- Assemble all 28 modules from `LINK/PUYO.LNK` to `.\obj\<mod>` and link `.\LINK\PUYO.LNK` to `COM/PUYO.S28` (`0x100000..0x123C23`, 0 diffs vs `COM/PUYO.S`).
- Combine with `ROBO.S`, `FIX1_ALL.S`, `GRAPHMD.S`, and `PUYOMUS.S` at `0x100000`:
  ```bash
  sega2500ad srec merge -o robo-3in1.bin --size 0x100000 \
    --srec COM/puyo.s28@-0x100000 --srec COM/ROBO.S \
    --srec COM/FIX1_ALL.S --srec COM/GRAPHMD.S --srec COM/PUYOMUS.S
  ```
  Matches `ROBOTO.S + PUYO.S` byte-for-byte (SHA-1 `3028743c62afdac144c0afc0bcf1f42bf3c766c8`).

## Sonic Compilation (3-in-1, 3 MB)

Source: `SONIC3in1/3IN1_SON/`.

Memory map:
- `0x000000..0x0FFFFF`: Sonic 2 (`SH2_OLDA.COM` + `SONIC.S28`)
- `0x100000..0x1FFFFF`: Mean Bean Machine (`robo-3in1.bin`)
- `0x200000..0x27FFFF`: Sonic 1 REV00 (`3IN1_SON/SONIC/`)
- `0x280000..0x287E83` (plus vectors/header at `0x000000..0x000201`): Selector (source absent from backup; slice from `ROM/SONIC_3I.COM`)

When building `3IN1_SON/SONIC/`:
- `LINK/DATA.LNK` starts at `0x1DC00`, so generate `LIB/DATA.LIB` with `--offset-expr '$200000'`.
- `LINK/TBL.LNK` and `LINK/ACTTBL.LNK` already relocate to `0x200000`, so generate `TBL.EQU` and `ACTTBL.EQU` without `--offset-expr`.
- Overlay `ac.s28`, `tbl.s28`, `acttbl.s28`, and `HEGBNK_.S` with `@-0x200000` (alongside unshifted `data.s28` and `HEGBNK.S`) to form the 512 KB slice (`sonic1-3in1.bin`).

Combining all four regions with `sega2500ad srec merge --size 0x300000` matches `ROM/SONIC_3I.COM` byte-for-byte (`header=0x91eb computed=0x91eb OK`, SHA-1 `109e6d7b31d00fbdb9d4ecb304d4ea19e96c8607`).

## Verified hashes

| Build | Size | Checksum | SHA-1 |
| --- | --- | --- | --- |
| `sonic1-jpn.gen` | `0x80000` | `0xAFC7` | `69e102855d4389c3fd1a8f3dc7d193f8eee5fe5b` |
| `sonic2.gen` (patched) | `0x100000` | `0x04FC` | `2db2378582fbb439f29f01da26ce9c96c448ebf3` |
| `robo-3in1.bin` (slice) | `0x100000` | n/a | `3028743c62afdac144c0afc0bcf1f42bf3c766c8` |
| `sonic1-3in1.bin` (slice) | `0x80000` | n/a | `ef83b1dea6650b31f62e36aca9d9542493a89d03` |
| `sonic-compilation.gen` | `0x300000` | `0x91EB` | `109e6d7b31d00fbdb9d4ecb304d4ea19e96c8607` |
