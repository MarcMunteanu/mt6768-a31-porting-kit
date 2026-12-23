"""Experimental deterministic first-stage module archive insertion.

Caller must validate the matched kernel bundle before invoking this helper.
No vendor replacement is performed here. Android first-stage init may load\nmodules listed in the inserted modules.load; runtime safety is not established.
"""
import gzip
import stat
import re
if __package__:
    from .a31_66_system_erofs import _parse, require
else:
    from a31_66_system_erofs import _parse, require


def insert(compressed, modules):
    raw = gzip.decompress(compressed)
    entries, block = _parse(raw)
    existing = {e["name"]: e for e in entries}
    require("lib" not in existing or stat.S_ISDIR(existing["lib"]["fields"][1]),
            "lib is not a directory")
    require(not any(n == "lib/modules" or n.startswith("lib/modules/")
                    for n in existing), "existing module tree requires explicit migration")
    required = {"modules.load", "modules.dep", "modules.alias", "modules.softdep"}
    require(required <= set(modules), "missing module indexes")
    require(all(re.fullmatch(r"[A-Za-z0-9_.-]+", n) and
                (n in required or n.endswith(".ko")) for n in modules),
            "unsafe module filename")
    order = modules["modules.load"].decode("ascii").splitlines()
    require(len(order) == len(set(order)) and set(order) ==
            {n for n in modules if n.endswith(".ko")} and bool(order),
            "module inventory mismatch")
    positions = {name: i for i, name in enumerate(order)}
    seen = set()
    for line in modules["modules.dep"].decode("ascii").splitlines():
        owner, sep, deps = line.partition(":")
        require(sep and owner in positions and owner not in seen, "invalid module dependency owner")
        seen.add(owner)
        require(all(d in positions and positions[d] < positions[owner] for d in deps.split()),
                "invalid module dependency order")
    require(seen == set(order), "incomplete dependency index")
    inode = max(e["fields"][0] for e in entries) + 1
    def encode(name, mode, data):
        nonlocal inode
        name = name.encode("ascii") + b"\0"
        fields = [inode, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), 0]
        inode += 1
        head = b"070701" + b"".join(("%08x" % x).encode() for x in fields) + name
        return head + bytes(-len(head) % 4) + data + bytes(-len(data) % 4)
    added = []
    if "lib" not in existing:
        added.append(encode("lib", stat.S_IFDIR | 0o755, b""))
    added.append(encode("lib/modules", stat.S_IFDIR | 0o755, b""))
    for name in sorted(modules):
        added.append(encode("lib/modules/" + name, stat.S_IFREG | 0o644, modules[name]))
    result = b"".join(e["encoded"] for e in entries[:-1]) + b"".join(added) + entries[-1]["encoded"]
    result += bytes(-len(result) % block)
    after, _ = _parse(result)
    actual = {e["name"]: e for e in after}
    require(all(actual[n]["encoded"] == e["encoded"] for n,e in existing.items()),
            "existing archive entry changed")
    require(all(actual["lib/modules/" + n]["data"] == v for n,v in modules.items()),
            "module archive round trip failed")
    return gzip.compress(result, compresslevel=9, mtime=0)
