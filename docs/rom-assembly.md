# S-records and Mega Drive ROM assembly

2500 A.D. linkers emit disjoint Motorola `.S28` / `.S` files for code, tables, data, and sound.

## `0xFF` fill

Fill gaps with `0xFF` (erased EPROM state), not `0x00`. Using `0x00` produces a wrong Mega Drive header checksum and triggers checksum lockouts (such as a red screen) on startup. `sega2500ad srec merge` defaults to `--fill 0xFF`.

## Header checksum

- Stored at `0x18E..0x18F` (16-bit big-endian).
- Computed over `0x200` through end of ROM (even length).
- Value is the sum of 16-bit big-endian words modulo `0x10000`.

```bash
sega2500ad srec checksum out.gen
sega2500ad srec checksum out.gen --fix -o out-fixed.gen
```

## Even / odd EPROM split

Splits a 16-bit ROM into even (offsets `0, 2, 4, ...`) and odd (`1, 3, 5, ...`) 8-bit images, like `EVENODD.EXE`:

```bash
sega2500ad srec split-eo out.gen out.even out.odd
```

## Overlay order

`sega2500ad srec merge` applies `--bin PATH[@ADDR]` and `--srec PATH[@OFFSET]` in command-line order:

```bash
sega2500ad srec info code.s28
sega2500ad srec merge -o out.gen --size 0x80000 \
  --bin base.bin@0x0 --srec code.s28 --srec data.s28@-0x200000 --fix-checksum
sega2500ad srec diff out.gen ref.gen
```
