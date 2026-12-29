#!/usr/bin/env python3
"""Keep the volume down + power reset of the MT6358 on Linux 6.6 (CT-056).

TOP_RST_MISC has the enable bits at 8 and 9 and the hold time at 12-13 (4.14 upmu_hw.h), like the MT6331.
Linux writes bits 5, 6 and 8-9 instead, which clears both enable bits. The driver also logs the register now.
"""
import re
import sys
from pathlib import Path

BITS = (("MTK_PMIC_PWRKEY_RST)", "MTK_PMIC_MT6331_PWRKEY_RST)"),
        ("MTK_PMIC_HOMEKEY_RST)", "MTK_PMIC_MT6331_HOMEKEY_RST)"),
        ("= MTK_PMIC_RST_DU_MASK,", "= MTK_PMIC_MT6331_RST_DU_MASK,"))
WANTED = ("#define MTK_PMIC_MT6331_RST_DU_MASK\tGENMASK(13, 12)\n",
          "#define MTK_PMIC_MT6331_PWRKEY_RST\tBIT(9)\n", "#define MTK_PMIC_MT6331_HOMEKEY_RST\tBIT(8)\n")
WRITE = "\tregmap_update_bits(keys->regmap, regs->pmic_rst_reg, mask, value);\n"
LOG = """\tif (regmap_read(keys->regmap, regs->pmic_rst_reg, &mask))
\t\tdev_err(keys->dev, "A31 button reset: cannot read the register\\n");
\telse
\t\tdev_info(keys->dev, "A31 button reset: register %#x, volume down %s, power %s\\n", mask,
\t\t\t mask & kregs_home->rst_en_mask ? "on" : "off",
\t\t\t mask & kregs_pwr->rst_en_mask ? "on" : "off");
"""


def patch(text):
    if any(text.count(line) != 1 for line in WANTED) or text.count(WRITE) != 1:
        raise ValueError("unexpected mtk-pmic-keys.c")
    blocks = re.findall(r"static const struct mtk_pmic_regs mt6358_regs = \{.*?\n\};\n", text, re.S)
    if len(blocks) != 1:
        raise ValueError("MT6358 table not found")
    new = blocks[0]
    for old, value in BITS:
        if new.count(old) != 1:
            raise ValueError("unexpected MT6358 table")
        new = new.replace(old, value)
    return text.replace(blocks[0], new).replace(WRITE, WRITE + LOG)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    path.write_text(patch(path.read_text()))
