"""Apply the A31 DVFSRC child lifetime fix to pinned GPL-2.0 sources."""
import difflib
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

START = "mtk-dvfsrc-start.c"
REG = "mtk-dvfsrc-regulator.c"
LOCK = {
    START: "0c797d0a10ee5d6f1ab38989f8ca0a1b48c6c52d5634bc482e9f0de66ce561cf",
    REG: "b5d5b046896cb6de60c455504c93af153911ee7aec3be365fd5ae8748fef6683",
}

HOOKS = """struct a31_hook {
	struct notifier_block nb;
	struct device *parent;
};

struct mtk_dvfsrc_start {
	struct a31_hook panic, die;
};

"""

REGISTER = """static int a31_attach(struct mtk_dvfsrc_start *state, struct device *parent)
{
	int ret;

	state->panic.parent = parent;
	state->panic.nb.notifier_call = panic_pause_dvfsrc;
	state->panic.nb.priority = INT_MAX;
	state->die = state->panic;

	ret = atomic_notifier_chain_register(&panic_notifier_list, &state->panic.nb);
	if (ret)
		return ret;
	ret = register_die_notifier(&state->die.nb);
	if (ret)
		atomic_notifier_chain_unregister(&panic_notifier_list, &state->panic.nb);
	return ret;
}

static int a31_start_remove(struct platform_device *pdev)
{
	struct mtk_dvfsrc_start *state = platform_get_drvdata(pdev);

	unregister_die_notifier(&state->die.nb);
	atomic_notifier_chain_unregister(&panic_notifier_list, &state->panic.nb);
	return 0;
}

"""


def once(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f"unexpected DVFSRC anchor {old!r}")
    return src.replace(old, new)


def startup(src):
    src = src[:src.index("struct mtk_dvfsrc_start {")] + HOOKS + src[src.index("static int panic_pause"):]
    src = src[:src.index("\tif (dvfsrc_drv)")] + """\tstruct a31_hook *hook = container_of(this, struct a31_hook, nb);

	mtk_dvfsrc_send_request(hook->parent, MTK_DVFSRC_CMD_FORCEOPP_REQUEST, 0xDEAD);

""" + src[src.index("\tif (atomic_cmpxchg"):]
    src = src[:src.index("static struct notifier_block panic_blk")] + REGISTER + src[src.index("/* We let"):]
    src = once(src, "\tdvfsrc->dev = &pdev->dev;\n\tdvfsrc_drv = dvfsrc;",
               "\tplatform_set_drvdata(pdev, dvfsrc);")
    begin = src.index("\tatomic_notifier_chain_register(&panic_notifier_list, &panic_blk);")
    src = src[:begin] + "\treturn a31_attach(dvfsrc, pdev->dev.parent);" + src[src.index("\n}", begin):]
    return once(src, "\t.probe\t= mtk_dvfsrc_start_probe,",
                "\t.probe\t= mtk_dvfsrc_start_probe,\n\t.remove\t= a31_start_remove,")


def core(src):
    src = once(src, "\tint irq_counter;", "\tint irq_counter;\n\tint timeout_irq;")
    src = once(src, "\t\tenable_irq(irq);", "\t\tdvfsrc->timeout_irq = irq;\n\t\tenable_irq(irq);")
    return once(src, """\tplatform_device_unregister(dvfsrc->regulator);
	platform_device_unregister(dvfsrc->icc);""", """\tif (dvfsrc->timeout_irq)
		disable_irq(dvfsrc->timeout_irq);
	platform_device_unregister(dvfsrc->dvfsrc_start);
	platform_device_unregister(dvfsrc->devfreq);
	platform_device_unregister(dvfsrc->icc);
	platform_device_unregister(dvfsrc->regulator);""")


def regression(parent):
    remove = parent[parent.index("static int mtk_dvfsrc_remove("):]
    remove = remove[:remove.index("\n}") + 2]
    test = """#include <limits.h>
#include <assert.h>
struct device { int x; };
struct platform_device { void *data; };
#define platform_get_drvdata(p) ((p)->data)
struct notifier_block { int priority; int (*notifier_call)(void); };
static int panic_pause_dvfsrc(void) { return 0; }
static struct notifier_block *panic, *die;
static int fail;
static int add(struct notifier_block **where, struct notifier_block *nb, int id) {
    assert(!*where && nb->priority == INT_MAX && nb->notifier_call);
    if (fail == id) return -id;
    *where = nb;
    return 0;
}
#define atomic_notifier_chain_register(h,n) add(&panic,n,1)
#define register_die_notifier(n) add(&die,n,2)
#define unregister_die_notifier(n) do { assert(die==(n)); die=0; } while(0)
#define atomic_notifier_chain_unregister(h,n) do { assert(!die && panic==(n)); panic=0; } while(0)
""" + HOOKS + REGISTER + """
struct mtk_dvfsrc { int timeout_irq, dvfsrc_start, devfreq, icc, regulator; };
static int order;
static void disable_irq(int i) { assert(i==42); order=5; }
static void platform_device_unregister(int id) { order=10*order+id; }
""" + remove + """
int main(void) {
    struct device dev = {0};
    struct mtk_dvfsrc_start state = {0};
    struct platform_device p = {&state};
    for (fail=2; fail>=1; --fail) {
        assert(a31_attach(&state,&dev)==-fail);
        assert(!panic && !die);
    }
    for (int i=0;i<2;i++) {
        assert(!a31_attach(&state,&dev));
        assert(panic==&state.panic.nb && die==&state.die.nb);
        assert(state.panic.parent==&dev && state.die.parent==&dev);
        assert(!a31_start_remove(&p) && !panic && !die);
    }
    struct mtk_dvfsrc core = {0,4,3,2,1};
    p.data=&core;
    assert(!mtk_dvfsrc_remove(&p) && order==4321);
    core.timeout_irq=42;
    assert(!mtk_dvfsrc_remove(&p) && order==54321);
}
"""
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "lifetime"
        subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-x", "c", "-", "-o", exe],
                       input=test, text=True, check=True)
        subprocess.run([exe], check=True)


if __name__ == "__main__":
    stage, output = map(Path, sys.argv[1:])
    patch = []
    for name in [START, REG, "mtk-dvfsrc.c"]:
        path = stage / name
        data = path.read_bytes()
        if name in LOCK and hashlib.sha256(data).hexdigest() != LOCK[name]:
            raise ValueError("unreviewed " + name)
        original = data.decode()
        if name == START:
            result = startup(original)
        elif name == REG:
            # Keep config.dev pointing to the OF provider. Release resources
            # on child unbind or partial probe failure.
            result = once(original, "devm_regulator_register(dev->parent,",
                          "devm_regulator_register(dev,")
        else:
            result = core(original)
            regression(result)
        patch.extend(difflib.unified_diff(original.splitlines(True), result.splitlines(True),
                                          "a/" + name, "b/" + name))
        path.write_text(result)
    output.write_text("".join(patch))
