#!/usr/bin/env python3
"""Log the button reset register of the MT6358 at start (CT-056).

a31_66_pmic_reset.py is the only tool that corrects the bits of the table. This one refuses a table it has not corrected.
"""
import sys
from pathlib import Path

if __package__:
    from .a31_66_pmic_reset import repair
else:
    from a31_66_pmic_reset import repair

WRITE = "\tregmap_update_bits(keys->regmap, regs->pmic_rst_reg, mask, value);\n"
LOG = """\tif (regmap_read(keys->regmap, regs->pmic_rst_reg, &mask))
\t\tdev_err(keys->dev, "A31 button reset: cannot read the register\\n");
\telse
\t\tdev_info(keys->dev, "A31 button reset: register %#x, volume down %s, power %s\\n", mask,
\t\t\t mask & kregs_home->rst_en_mask ? "on" : "off",
\t\t\t mask & kregs_pwr->rst_en_mask ? "on" : "off");
"""


def patch(text):
    if repair(text) != text:
        raise ValueError("the MT6358 table still has the wrong reset bits")
    if text.count(WRITE) != 1 or LOG in text:
        raise ValueError("unexpected mtk-pmic-keys.c")
    return text.replace(WRITE, WRITE + LOG)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    path.write_text(patch(path.read_text()))
