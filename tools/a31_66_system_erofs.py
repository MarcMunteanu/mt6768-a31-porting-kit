"""Add the audited A315F EROFS system alternative without changing AVB policy.

The public transform accepts only the pinned stock gzip ramdisk. Private
ramdisk bytes are never included in the JSON report.
"""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import stat


STOCK_GZIP_SHA256 = "2fd0c06bc73a1ac50895c124816c7f547f897e97d2149427606ceb0090729f7e"
STOCK_FSTAB_SHA256 = "b63a9b3f42af1d2d88398f1b2792a4ebb3d014fd7e59173f933556e88bf4514c"
PROFILE = "a315f-stock-system-erofs-fallback-v1"
FSTAB = "fstab.mt6768"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _parse(data):
    """Parse one newc/CRC archive and retain each entry's original encoding."""
    pos, entries, seen = 0, [], set()
    while True:
        start = pos
        require(pos + 110 <= len(data), "truncated CPIO header")
        magic = data[pos:pos + 6]
        require(magic in (b"070701", b"070702"), "unsupported CPIO format")
        raw_header = data[pos:pos + 110]
        fields = []
        for offset in range(6, 110, 8):
            part = raw_header[offset:offset + 8]
            require(re.fullmatch(rb"[0-9a-fA-F]{8}", part), "invalid CPIO integer")
            fields.append(int(part, 16))
        size, namesize = fields[6], fields[11]
        require(2 <= namesize <= 4096, "invalid CPIO name size")
        name_end = pos + 110 + namesize
        require(name_end <= len(data), "truncated CPIO name")
        raw_name = data[pos + 110:name_end]
        require(raw_name[-1:] == b"\0" and b"\0" not in raw_name[:-1], "invalid CPIO name")
        try:
            name = raw_name[:-1].decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("invalid CPIO name encoding") from error
        require(not name.startswith("/") and ".." not in name.split("/"), "unsafe CPIO path")
        require(name == "." or all(part not in ("", ".", "..") for part in name.split("/")),
                "ambiguous CPIO path")
        require(name not in seen, "duplicate CPIO path")
        seen.add(name)
        payload = (name_end + 3) & ~3
        end = (payload + size + 3) & ~3
        require(end <= len(data), "truncated CPIO data")
        require(not any(data[name_end:payload]) and not any(data[payload + size:end]),
                "nonzero CPIO alignment padding")
        value = data[payload:payload + size]
        if magic == b"070701":
            require(fields[12] == 0, "unexpected newc checksum")
        else:
            require(fields[12] == sum(value) & 0xffffffff, "CPIO CRC mismatch")
        entries.append({"name": name, "fields": fields, "data": value,
                        "header": raw_header, "name_area": data[pos + 110:payload],
                        "encoded": data[start:end]})
        pos = end
        if name == "TRAILER!!!":
            require(size == 0, "nonempty CPIO trailer")
            break
    require(not any(data[pos:]), "unexpected trailing CPIO content")
    block = 512 if len(data) % 512 == 0 else 4
    require(len(data) - pos == (-pos) % block, "unreviewed CPIO trailing padding")
    return entries, block


def _fstab(data):
    require(b"\0" not in data, "NUL in fstab")
    lines = data.splitlines(keepends=True)
    selected = []
    for index, line in enumerate(lines):
        if not line.strip() or line.lstrip().startswith(b"#"):
            continue
        fields = line.split()
        if len(fields) >= 2 and fields[1] == b"/system":
            selected.append((index, line, fields))
    require(len(selected) == 1, "ambiguous system fstab entries")
    index, line, fields = selected[0]
    require(len(fields) == 5 and fields[:4] == [b"system", b"/system", b"ext4", b"ro"],
            "unexpected system fstab contract")
    flags = fields[4].split(b",")
    require(b"avb=vbmeta" in flags and b"logical" in flags and
            b"first_stage_mount" in flags and
            b"avb_keys=/avb/q-gsi.avbpubkey:/avb/r-gsi.avbpubkey:/avb/s-gsi.avbpubkey" in flags,
            "unexpected first-stage security policy")
    match = re.fullmatch(rb"system[ \t]+/system[ \t]+(?P<fs>ext4)[ \t]+ro[ \t]+[^\r\n]+\r?\n", line)
    require(match is not None, "unreviewed fstab formatting")
    start, end = match.span("fs")
    alternative = line[:start] + b"erofs" + line[end:]
    # Keep the complete original entry immediately after its new alternative.
    result = b"".join(lines[:index] + [alternative, line] + lines[index + 1:])
    require(result.replace(alternative, b"", 1) == data, "unrelated fstab mutation")
    return result


def _rewrite_cpio(data):
    entries, block = _parse(data)
    targets = [entry for entry in entries if entry["name"] == FSTAB]
    require(len(targets) == 1, "missing root fstab")
    target = targets[0]
    require(stat.S_ISREG(target["fields"][1]) and target["fields"][4] == 1,
            "fstab must be an ordinary single-link file")
    replacement = _fstab(target["data"])
    header = bytearray(target["header"])
    header[54:62] = f"{len(replacement):08x}".encode()
    if header[:6] == b"070702":
        header[102:110] = f"{sum(replacement) & 0xffffffff:08x}".encode()
    new_entry = bytes(header) + target["name_area"] + replacement + bytes(-len(replacement) % 4)
    output = b"".join(new_entry if entry is target else entry["encoded"] for entry in entries)
    output += bytes(-len(output) % block)
    after, after_block = _parse(output)
    require(after_block == block and len(after) == len(entries), "changed archive structure")
    for old, new in zip(entries, after):
        require(old["name"] == new["name"], "changed archive order")
        if old is target:
            expected = list(old["fields"])
            expected[6] = len(replacement)
            if old["header"][:6] == b"070702":
                expected[12] = sum(replacement) & 0xffffffff
            require(new["fields"] == expected and new["data"] == replacement,
                    "changed fstab metadata")
        else:
            require(old["encoded"] == new["encoded"], "changed another CPIO entry")
    return output, target["data"], replacement, len(entries) - 1


def transform(compressed):
    require(sha(compressed) == STOCK_GZIP_SHA256, "unreviewed stock ramdisk")
    try:
        original = gzip.decompress(compressed)
    except (OSError, EOFError) as error:
        raise ValueError("invalid pinned gzip ramdisk") from error
    entries, _ = _parse(original)
    fstab = next((entry["data"] for entry in entries if entry["name"] == FSTAB), b"")
    require(sha(fstab) == STOCK_FSTAB_SHA256, "unreviewed stock fstab")
    rewritten, old_fstab, new_fstab, count = _rewrite_cpio(original)
    stream = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=stream, compresslevel=9, mtime=0) as out:
        out.write(rewritten)
    result = stream.getvalue()
    require(gzip.decompress(result) == rewritten, "gzip round-trip failed")
    report = {"schema": 1, "profile": PROFILE,
              "source_ramdisk_sha256": sha(compressed), "output_ramdisk_sha256": sha(result),
              "source_cpio_sha256": sha(original), "output_cpio_sha256": sha(rewritten),
              "source_fstab_sha256": sha(old_fstab), "output_fstab_sha256": sha(new_fstab),
              "entry_count": count, "changed_entries": [FSTAB],
              "system_filesystem_order": ["erofs", "ext4"],
              "all_other_entry_bytes_unchanged": True,
              "metadata_preserved": True, "avb_flags_and_keys_preserved": True,
              "physical_boot_verified": False, "root_cause_proven": False}
    return result, report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "output", "report"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    output, report = transform(args.input.read_bytes())
    args.output.write_bytes(output)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
