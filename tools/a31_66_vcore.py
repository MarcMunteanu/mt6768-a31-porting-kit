"""Stage A315F DVFSRC with explicit board and firmware opt-in."""
import difflib
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

GUARD = """static bool a31_valid_opp(const struct dvfsrc_soc_data *soc, unsigned long index)
{
	return soc->opps_desc && index < soc->num_opp_desc &&
		soc->opps_desc[index].opps && soc->opps_desc[index].num_opp;
}

"""


IRQ = r"""static int a31_prepare_irq(struct platform_device *pdev, struct mtk_dvfsrc *dvfsrc)
{
	struct device_node *np = pdev->dev.of_node;
	int irq, ret;

	if (!of_property_read_bool(np, "interrupts") &&
	    !of_property_read_bool(np, "interrupts-extended"))
		return 0;

	irq = platform_get_irq(pdev, 0);
	if (irq <= 0)
		return irq ? irq : -EINVAL;

	ret = devm_request_threaded_irq(&pdev->dev, irq, NULL,
			mtk_dvfsrc_irq_handler_thread, IRQF_ONESHOT | IRQF_NO_AUTOEN,
			"dvfsrc", dvfsrc);
	return ret ? ret : irq;
}

"""


def stage_irq(source):
    begin = source.index("static int mtk_dvfsrc_probe(")
    end = source.index("\tdvfsrc->regulator = platform_device_register_data", begin)
    probe = source[begin:end]
    probe = probe[:probe.index("\tret = devm_request_threaded_irq(")]
    probe = probe.replace("\tint ret;", "\tint ret, irq;")
    pos = probe.index("\tspin_lock_init(&dvfsrc->req_lock);")
    probe = probe[:pos] + """\tirq = a31_prepare_irq(pdev, dvfsrc);
	if (irq < 0)
		return dev_err_probe(&pdev->dev, irq, "DVFSRC interrupt setup failed\\n");

""" + probe[pos:]
    result = source[:begin] + IRQ + probe + source[end:]
    pos = result.index("\treturn 0;\n\nunregister_start:")
    return result[:pos] + """\tif (irq > 0) {
		dvfsrc_write(dvfsrc, DVFSRC_INT_EN,
			     dvfsrc_read(dvfsrc, DVFSRC_INT_EN) | 0x2);
		enable_irq(irq);
	}

""" + result[pos:]


def prepare(data):
    if hashlib.sha256(data).hexdigest() != "94eb1bedef4ae342b1d0c51c923818d2402284510756ad65e6fc500ec65d4259":
        raise ValueError("unreviewed DVFSRC core")
    source = data.decode()
    probe = "static int mtk_dvfsrc_probe("
    assign = "dvfsrc->dram_type = ares.a1;"
    publish = "#ifdef DVFSRC_OPP_BW_QUERY\n\tdram_type = dvfsrc->dram_type;"
    if source.count(probe) != 1 or source.count(assign) != 2 or source.count(publish) != 1:
        raise ValueError("DVFSRC probe changed")
    result = source.replace(probe, GUARD + probe)
    # No descriptor in this pinned tree initializes power domains. Reject
    # domain-dependent SoCs rather than linking an unavailable notifier.
    if ".num_domains" in source or ".domains" in source:
        raise ValueError("SCPSYS integration required")
    begin = result.index("static int dvfsrc_set_performance(")
    end = result.index("static irqreturn_t mtk_dvfsrc_irq_handler_thread", begin)
    result = result[:begin] + result[end:]
    result = result.replace('#include "mtk-scpsys.h"\n', '')
    result = result.replace("\tif (dvfsrc->dvd->num_domains)\n\t\tpstate_notifier_register(dvfsrc);\n", "")
    anchor = "\tdvfsrc->dev = &pdev->dev;"
    if result.count(anchor) != 1 or "pstate_notifier_register" in result:
        raise ValueError("unexpected domain or probe path")
    result = result.replace(anchor, """\tif (dvfsrc->dvd->num_domains ||
	    !of_machine_is_compatible("samsung,a31") ||
	    !of_device_is_compatible(pdev->dev.of_node, "mediatek,mt6768-dvfsrc") ||
	    !of_property_read_bool(pdev->dev.of_node, "samsung,a315f-vcore-verified"))
		return -ENODEV;
""" + anchor)
    if result.index("samsung,a315f-vcore-verified") > result.index("devm_ioremap_resource"):
        raise ValueError("board check after MMIO")
    # Check the full firmware result before narrowing it to int.
    for tabs in (3, 2):
        line = "\n" + "\t"*tabs + assign
        guard = "\n" + "\t"*tabs + "if (!a31_valid_opp(dvfsrc->dvd, ares.a1))"
        result = result.replace(line, guard + "\n" + "\t"*(tabs+1) + "return -EINVAL;" + line)
    if result.count("!a31_valid_opp(") != 2:
        raise ValueError("missing DRAM type guard")
    # A failed or skipped firmware init must not publish an empty descriptor.
    return stage_irq(result).replace(publish, "\tif (!dvfsrc->dvfsrc_enable)\n\t\treturn -ENODEV;\n\n" + publish)


def test_guard():
    src = """#include <stdbool.h>
#include <limits.h>
#include <errno.h>
#include <stddef.h>
#include <string.h>
struct device_node { int mask; };
struct platform_device { struct { struct device_node *of_node; } dev; };
struct mtk_dvfsrc { int dummy; };
static int lookup, requests, number, failure;
static bool of_property_read_bool(struct device_node *np, const char *key) {
    return np->mask & (!strcmp(key, "interrupts") ? 1 :
                       !strcmp(key, "interrupts-extended") ? 2 : 0);
}
#define platform_get_irq(p, idx) (++lookup, number)
#define IRQF_ONESHOT 1
#define IRQF_NO_AUTOEN 2
#define devm_request_threaded_irq(d, n, h, t, flags, name, data) \\
    (++requests, ((n) == number && (flags) == 3 && (data)) ? failure : -1)
""" + IRQ + """
struct dvfsrc_opp_desc { const int *opps; unsigned num_opp; };
struct dvfsrc_soc_data { const struct dvfsrc_opp_desc *opps_desc; unsigned num_opp_desc; };
""" + GUARD + """
int main(void) {
    struct mtk_dvfsrc core = {0};
    struct device_node np = {0};
    struct platform_device p = {{&np}};
    if (a31_prepare_irq(&p, &core) || lookup || requests) return 2;
    for (np.mask = 1; np.mask <= 3; np.mask++) {
        lookup = requests = failure = 0;
        number = -517;
        if (a31_prepare_irq(&p, &core) != -517 || requests) return 3;
        number = 0;
        if (a31_prepare_irq(&p, &core) != -EINVAL || requests) return 4;
        number = 42;
        failure = -EBUSY;
        if (a31_prepare_irq(&p, &core) != -EBUSY || requests != 1) return 5;
        failure = 0;
        if (a31_prepare_irq(&p, &core) != 42 || requests != 2 || lookup != 4) return 6;
    }
    int opp = 1;
    const struct dvfsrc_opp_desc desc[] = {{0}, {&opp,1}, {0}, {&opp,1}, {&opp,0}};
    const struct dvfsrc_soc_data soc = {desc,5};
    for (unsigned i=0; i<=5; ++i)
        if (a31_valid_opp(&soc,i) != (i==1 || i==3)) return 1;
    return a31_valid_opp(&soc, ULONG_MAX) || a31_valid_opp(&soc, 0x100000001UL);
}
"""
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp)/"guard"
        subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-x", "c", "-", "-o", exe],
                       input=src, text=True, check=True)
        subprocess.run([exe], check=True)


if __name__ == "__main__":
    test_guard()
    path, patch = map(Path, sys.argv[1:])
    original = path.read_bytes()
    result = prepare(original)
    patch.write_text("".join(difflib.unified_diff(original.decode().splitlines(True),
        result.splitlines(True), "a/drivers/soc/mediatek/mtk-dvfsrc.c",
        "b/drivers/soc/mediatek/mtk-dvfsrc.c")))
    path.write_text(result)
