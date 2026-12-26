#!/usr/bin/env python3
"""Honour Samsung's skip-gpio-request in the fixed regulator driver.

The stock device tree describes some enable pins twice. The copy with
skip-gpio-request must not change the pin at probe. Linux ignores the property and drives
the pin low at probe, which cuts the panel supplies that LK turned on (CT-021).
"""
import argparse
from pathlib import Path
if __package__:
    from .a31_66_rtc_dedup import check
else:
    from a31_66_rtc_dedup import check

OLD = "\tgflags |= GPIOD_FLAGS_BIT_NONEXCLUSIVE;\n"
NEW = """\t/* Samsung: the bootloader or another node owns this pin. Keep its state. */
\tif (device_property_read_bool(&pdev->dev, "skip-gpio-request"))
\t\tgflags = GPIOD_ASIS;
""" + OLD
INCLUDE = "#include <linux/platform_device.h>\n"


def transform(source):
    check("skip-gpio-request" not in source, "fixed regulator driver is already patched")
    check(source.count(OLD) == 1, "expected one shared GPIO flag")
    check(source.count(INCLUDE) == 1, "expected one platform device include")
    return source.replace(OLD, NEW).replace(INCLUDE, INCLUDE + "#include <linux/property.h>\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="fixed.c, changed in place")
    path = parser.parse_args().source
    path.write_text(transform(path.read_text()))


if __name__ == "__main__":
    main()
