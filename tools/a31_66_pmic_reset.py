#!/usr/bin/env python3
"""MT6358-only reset mapping repair and compiled ELF gate. No device access.

Reference: Samsung SM-A315F 7094c6dc, mt6768/include/mach/upmu_hw.h:
TOP_RST_MISC=0x14c, HOMEKEY_RST_EN_SHIFT=8, PWRKEY_RST_EN_SHIFT=9,
PWRKEY_RST_TD_SHIFT=12 (mask 3). Do not alter other PMIC variants.
"""
import argparse
from pathlib import Path
import re
import struct

TABLE = re.compile(r"static const struct mtk_pmic_regs mt6358_regs = \{.*?\n\};", re.S)
OLD = ("MTK_PMIC_PWRKEY_RST", "MTK_PMIC_HOMEKEY_RST", "MTK_PMIC_RST_DU_MASK")
NEW = ("BIT(9)", "BIT(8)", "GENMASK(13, 12)")


def repair(text):
    matches = list(TABLE.finditer(text))
    if len(matches) != 1:
        raise ValueError("expected exactly one MT6358 table")
    match = matches[0]
    before = match.group()
    if all(before.count(x) == 1 for x in NEW) and not any(x in before for x in OLD):
        return text
    if not all(before.count(x) == 1 for x in OLD) or any(x in before for x in NEW):
        raise ValueError("unreviewed MT6358 table: refusing partial or drifted repair")
    after = before
    for old, new in zip(OLD, NEW):
        after = after.replace(old, new)
    return text[:match.start()] + after + text[match.end():]


def verify_elf(data):
    """Read the actual 48-byte table in an unstripped ARM64 LE vmlinux."""
    if data[:6] != b'\x7fELF\x02\x01' or struct.unpack_from('<H', data, 18)[0] != 183:
        raise ValueError("expected ARM64 ELF64 little endian")
    shoff = struct.unpack_from('<Q', data, 40)[0]
    entsize, count = struct.unpack_from('<HH', data, 58)
    if entsize != 64 or not count:
        raise ValueError("unsupported ELF section table")
    sections = [struct.unpack_from('<IIQQQQIIQQ', data, shoff+i*entsize) for i in range(count)]
    found = []
    for sec in sections:
        if sec[1] != 2:
            continue
        if sec[9] != 24:
            raise ValueError("unsupported symbol entry size")
        strings = sections[sec[6]]
        names = data[strings[4]:strings[4]+strings[5]]
        for pos in range(sec[4], sec[4]+sec[5], sec[9]):
            name, _, _, index, value, size = struct.unpack_from('<IBBHQQ', data, pos)
            end = names.find(b'\0', name)
            symbol = names[name:end]
            if symbol == b'mt6358_regs' or symbol.startswith(b'mt6358_regs.'):
                # Other translation units use this local name for unrelated
                # PMIC tables (e.g. a 232-byte table in the real image70).
                if size != 48:
                    continue
                if not 0 < index < len(sections):
                    raise ValueError("unexpected MT6358 table section")
                target = sections[index]
                relative = value-target[3]
                if target[1] == 8 or relative < 0 or relative+size > target[5]:
                    raise ValueError("MT6358 table outside file-backed section")
                words = struct.unpack_from('<12I', data, target[4]+relative)
                if (words[4], words[9], words[10], words[11]) != (0x200, 0x100, 0x14c, 0x3000):
                    raise ValueError("compiled MT6358 reset mapping is incorrect: " + str(words))
                found.append(symbol.decode())
    if len(found) != 1:
        raise ValueError("expected one compiled MT6358 table, got " + str(found))
    return found[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--source', type=Path)
    group.add_argument('--vmlinux', type=Path)
    args = parser.parse_args()
    if args.source:
        before = args.source.read_text()
        after = repair(before)
        if after != before:
            args.source.write_text(after)
        print('MT6358-only reset mapping checked; physical reset is NOT verified')
    else:
        print('Compiled reset table verified:', verify_elf(args.vmlinux.read_bytes()))


if __name__ == '__main__':
    main()
