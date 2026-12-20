"""Check the imported symbol CRCs of the original connadp and WMT modules."""
import json
from pathlib import Path
import sys


def exports(lines):
    result = {}
    for line in lines:
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) < 4:
            raise ValueError("invalid Module.symvers row")
        crc, name = int(fields[0], 16), fields[1]
        if not 0 <= crc <= 0xffffffff:
            raise ValueError("invalid symbol CRC")
        if name in result and result[name] != crc:
            raise ValueError("conflicting providers for " + name)
        result[name] = crc
    return result


def check_imports(lines, providers):
    seen = {}
    for line in lines:
        if not line.strip():
            continue
        fields = line.split()
        if len(fields) != 2:
            raise ValueError("invalid module version row")
        crc, name = int(fields[0], 16), fields[1]
        if name in seen:
            raise ValueError("duplicate imported symbol " + name)
        if name not in providers or providers[name] != crc:
            raise ValueError("missing or mismatched imported CRC " + name)
        seen[name] = crc
    if "module_layout" not in seen:
        raise ValueError("missing module_layout version")
    return len(seen)


def verify(root):
    release = (root / "kernel.release").read_text().strip()
    if not release or len(release.split()) != 1:
        raise ValueError("invalid kernel release")
    kernel = (root / "kernel.symvers").read_text().splitlines()
    adapter = (root / "connadp.symvers").read_text().splitlines()
    report = {"kernel_release": release, "modules": {},
              "physical_load_verified": False, "flashable": False}
    for name, providers in (("connadp", exports(kernel)),
                            ("wmt_drv", exports(kernel + adapter))):
        magic = (root / (name + ".vermagic")).read_text().split()
        if not magic or magic[0] != release or "modversions" not in magic or "aarch64" not in magic:
            raise ValueError("module release, modversions or architecture mismatch " + name)
        count = check_imports((root / (name + ".versions")).read_text().splitlines(), providers)
        deps = (root / (name + ".depends")).read_text().strip().split(",")
        if name == "wmt_drv" and "connadp" not in deps:
            raise ValueError("WMT did not retain the connadp provider dependency")
        report["modules"][name] = {"imported_versions_checked": count,
                                    "dependencies": [x for x in deps if x]}
    return report


if __name__ == "__main__":
    root = Path(sys.argv[1])
    report = verify(root)
    (root / "module-versions.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, sort_keys=True))
