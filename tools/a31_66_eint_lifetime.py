#!/usr/bin/env python3
"""A31-only EINT init/unwind port on already verified debounce source.

No platform driver registration. The IRQ bank geometry and physical unbind
ordering are separate hardware gates.
"""
import argparse
import hashlib
from pathlib import Path

PINS = {
    "mtk-eint.c": "47b346fba0b545732132be817b5def70fc1c8a41fff44ce96af9e0ef775f3859",
    "pinctrl-paris.c": "f1b1488334a71218d64da70f352f527bdd87b3bfa821af46513d624bbdf60d69",
    "pinctrl-mtk-common-v2.c": "a51ddca462708b033f769b72ff54e9f4459fbef6dae98c6c42d4802f29c93745",
}


def replace(s, old, new):
    if s.count(old) != 1:
        raise ValueError("unexpected anchor: " + old[:90])
    return s.replace(old, new, 1)


def eint(s):
    s = replace(s, "#include <linux/delay.h>", "#include <linux/delay.h>\n#include <linux/interrupt.h>")
    s = replace(s, "int mtk_eint_do_init(struct mtk_eint *eint)\n{\n\tint i;",
        """static void a31_eint_dispose_domain(struct mtk_eint *eint)
{
	unsigned int i, virq;

	for (i = 0; i < eint->hw->ap_num; i++) {
		virq = irq_find_mapping(eint->domain, i);
		if (virq)
			irq_dispose_mapping(virq);
	}
	irq_domain_remove(eint->domain);
	eint->domain = NULL;
}

static void a31_eint_release(void *data)
{
	struct mtk_eint *eint = data;
	unsigned int i;

	for (i = 0; i < eint->hw->ap_num; i += 32)
		writel(~0U, eint->base + eint->regs->mask_set + i / 8);
	irq_set_chained_handler_and_data(eint->irq, NULL, NULL);
	synchronize_irq(eint->irq);
	a31_eint_dispose_domain(eint);
}

int mtk_eint_do_init(struct mtk_eint *eint)
{
	bool a31 = of_device_is_compatible(eint->dev->of_node,
					   "mediatek,mt6768-pinctrl");
	int i;""")
    s = replace(s, "int virq = irq_create_mapping(eint->domain, i);\n\n\t\tirq_set_chip_and_handler",
        """int virq = irq_create_mapping(eint->domain, i);

		if (a31 && !virq) {
			a31_eint_dispose_domain(eint);
			return -ENOMEM;
		}

		irq_set_chip_and_handler""")
    s = replace(s, "\n\treturn 0;\n}\nEXPORT_SYMBOL_GPL(mtk_eint_do_init);",
        """
	if (a31)
		return devm_add_action_or_reset(eint->dev, a31_eint_release, eint);

	return 0;
}
EXPORT_SYMBOL_GPL(mtk_eint_do_init);""")
    # Native request_resources locks the GPIO before programming pinmux.
    # On A31 a failed pinmux write must release that lock before returning.
    s = replace(s, """	if (err < 0) {
		dev_err(eint->dev, "Can not eint mode\\n");
		return err;
	}""",
        """	if (err < 0) {
		if (of_device_is_compatible(eint->dev->of_node,
					    "mediatek,mt6768-pinctrl"))
			gpiochip_unlock_as_irq(gpio_c, gpio_n);
		dev_err(eint->dev, "Can not eint mode\\n");
		return err;
	}""")
    # Avoid dereferencing an invalid GPIO translation in the release path.
    s = replace(s, """	eint->gpio_xlate->get_gpio_n(eint->pctl, d->hwirq, &gpio_n,
				     &gpio_c);

	gpiochip_unlock_as_irq(gpio_c, gpio_n);""",
        """	int ret;

	ret = eint->gpio_xlate->get_gpio_n(eint->pctl, d->hwirq, &gpio_n,
					   &gpio_c);
	if (ret < 0 && of_device_is_compatible(eint->dev->of_node,
					       "mediatek,mt6768-pinctrl"))
		return;

	gpiochip_unlock_as_irq(gpio_c, gpio_n);""")
    return s


def common(s):
    s = replace(s, "\tint ret;\n\n\tif (!IS_ENABLED(CONFIG_EINT_MTK))\n\t\treturn 0;",
        """	bool a31 = of_device_is_compatible(np, "mediatek,mt6768-pinctrl");
	int ret;

	if (!IS_ENABLED(CONFIG_EINT_MTK))
		return a31 ? -EOPNOTSUPP : 0;""")
    s = replace(s, """	hw->eint->irq = irq_of_parse_and_map(np, 0);
	if (!hw->eint->irq) {
		ret = -EINVAL;
		goto err_free_eint;
	}""",
        """	if (a31) {
		/* Preserve deferred IRQ providers rather than turning them into EINVAL. */
		ret = platform_get_irq(pdev, 0);
		if (ret < 0)
			goto err_free_eint;
		hw->eint->irq = ret;
	} else {
		hw->eint->irq = irq_of_parse_and_map(np, 0);
		if (!hw->eint->irq) {
			ret = -EINVAL;
			goto err_free_eint;
		}
	}""")
    s = replace(s, "\treturn mtk_eint_do_init(hw->eint);\n\nerr_free_eint:",
        """	ret = mtk_eint_do_init(hw->eint);
	if (a31 && ret)
		goto err_free_eint;
	return ret;

err_free_eint:""")
    return s


def paris(s):
    s = replace(s, "#include <linux/module.h>", "#include <linux/module.h>\n#include <linux/of.h>")
    s = replace(s, """	err = mtk_build_eint(hw, pdev);
	if (err)
		dev_warn""",
        """	err = mtk_build_eint(hw, pdev);
	if (err && of_device_is_compatible(dev->of_node, "mediatek,mt6768-pinctrl"))
		return dev_err_probe(dev, err, "Failed to initialize required A31 EINT\\n");
	if (err)
		dev_warn""")
    return s


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    if a.source.resolve() == a.output.resolve():
        raise ValueError("refuse in-place transformation")
    a.output.mkdir(parents=True, exist_ok=True)
    for name, transform in (("mtk-eint.c", eint), ("pinctrl-mtk-common-v2.c", common), ("pinctrl-paris.c", paris)):
        raw = (a.source / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != PINS[name]:
            raise ValueError("unreviewed " + name)
        (a.output / name).write_text(transform(raw.decode()))


if __name__ == "__main__":
    main()
