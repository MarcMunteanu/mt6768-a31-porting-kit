"""Validate staged A31 modules without loading anything."""
import graphlib
import subprocess
import sys
from pathlib import Path

NAMES = set("""mod-core-muic mod-muic-notifier mod-s2mu106-core mod-s2mu106-muic
s2mu106_fuelgauge iommu_debug irq-dbg mmprofile mtk-smi mtk-smi-dbg mtk-cmdq-drv-ext""".split())


def ordered(rows):
    graph = {}
    for row in rows:
        module, deps = row.split(":")
        if module in graph:
            raise ValueError(module)
        graph[module] = deps.split()
    expected = {"extra/" + name + ".ko" for name in NAMES}
    if set(graph) != expected or any(set(v) - expected for v in graph.values()):
        raise ValueError("unexpected module inventory")
    order = list(graphlib.TopologicalSorter(graph).static_order())
    for consumer, providers in {
        "mtk-cmdq-drv-ext": ["mtk-smi-dbg", "iommu_debug", "irq-dbg", "mmprofile"],
        "mtk-smi-dbg": ["mtk-smi"],
        "mod-s2mu106-muic": ["mod-core-muic", "mod-s2mu106-core"],
    }.items():
        if any("extra/" + p + ".ko" not in graph["extra/" + consumer + ".ko"] for p in providers):
            raise ValueError(consumer)
    return order


def flat_metadata(rows, order, aliases, softdeps):
    """Translate only the reviewed extra/ layout to a flat Android module directory."""
    if ordered(rows) != order:
        raise ValueError("inconsistent load order")
    names = {Path(path).stem.replace("-", "_") for path in order}
    if len(names) != len(order):
        raise ValueError("ambiguous normalized module name")
    alias_lines = []
    for line in aliases:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split()
        if len(fields) != 3 or fields[0] != "alias" or fields[2].replace("-", "_") not in names:
            raise ValueError("unknown alias target: " + line)
        alias_lines.append(line)
    if not alias_lines:
        raise ValueError("missing depmod aliases")
    if any(line.strip() and not line.lstrip().startswith("#") for line in softdeps):
        raise ValueError("new soft dependency requires order review")
    deps = []
    for line in rows:
        path, providers = line.split(":")
        deps.append(Path(path).name + ":" + "".join(" " + Path(x).name for x in providers.split()))
    return {"modules.dep": deps, "modules.load": [Path(x).name for x in order],
            "modules.alias": alias_lines, "modules.softdep": ["# No soft dependencies"]}


def stage_flat(base, dest, rows, order):
    metadata = flat_metadata(rows, order, (base / "modules.alias").read_text().splitlines(),
                             (base / "modules.softdep").read_text().splitlines())
    if set(dest.iterdir()) != {dest / name for name in metadata["modules.load"]}:
        raise ValueError("unexpected destination inventory")
    for item in order:
        target = dest / Path(item).name
        if target.is_symlink() or target.read_bytes() != (base / item).read_bytes():
            raise ValueError("module changed after depmod: " + item)
    for name, lines in metadata.items():
        (dest / name).write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    root, release, *output = sys.argv[1:]
    if len(output) > 1:
        raise ValueError("expected at most one staging directory")
    base = Path(root) / "lib/modules" / release
    rows = (base / "modules.dep").read_text().splitlines()
    order = ordered(rows)
    for item in order:
        result = subprocess.check_output(
            ["modprobe", "-C", "/dev/null", "-d", root, "-S", release,
             "--show-depends", Path(item).stem], text=True)
        paths = [Path(line.split()[1]).relative_to(base).as_posix()
                 for line in result.splitlines() if line.startswith("insmod ")]
        if not paths or paths[-1] != item or any(p not in order[:order.index(item)] for p in paths[:-1]):
            raise ValueError(result)
    if output:
        stage_flat(base, Path(output[0]), rows, order)
    print(*(Path(p).name for p in order), sep="\n")
