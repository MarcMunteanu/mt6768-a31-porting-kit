"""Offline reserved-memory feasibility; never predicts bootloader placement."""


def feasible_ranges(size, alignment, banks, fixed, alloc_ranges=None):
    """Return half-open free intervals capable of holding an aligned allocation.

    All input intervals are half-open physical address pairs. Each request is
    evaluated independently; simultaneous allocation is not established.
    """
    if size <= 0 or alignment <= 0 or alignment & (alignment - 1):
        raise ValueError('invalid size or alignment')
    banks, fixed = list(banks), list(fixed)
    allowed = banks if alloc_ranges is None else list(alloc_ranges)
    for start, end in banks + fixed + allowed:
        if not 0 <= start < end <= 2**64:
            raise ValueError('invalid physical interval')
    # Normalize overlapping/adjacent DRAM banks before testing contiguous heaps.
    def merge(intervals):
        merged = []
        for lo, hi in sorted(intervals):
            if merged and lo <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(hi, merged[-1][1]))
            else:
                merged.append((lo, hi))
        return merged

    banks, allowed, fixed = merge(banks), merge(allowed), merge(fixed)
    result = set()
    for lo, hi in banks:
        for a, b in allowed:
            spans = [(max(lo, a), min(hi, b))]
            for x, y in fixed:
                spans = [(p, q) for l, h in spans for p, q in
                         ((l, min(h, x)), (max(l, y), h)) if p < q]
            for l, h in spans:
                start = (l + alignment - 1) & -alignment
                if start + size <= h:
                    result.add((start, h))
    return sorted(result)


def joint_witness(requests):
    """Place up to seven requests in precomputed aligned free intervals.

    Try each address order. For a given order the earliest legal placement
    leaves at least as much space for every later request as any other choice.
    This proves geometric feasibility only, without predicting memblock order.
    """
    if len(requests) > 7:
        raise ValueError("unreviewed allocation inventory")

    for path, request in requests.items():
        size, quantum = request["size"], request["alignment"]
        if size <= 0 or quantum <= 0 or quantum & (quantum - 1):
            raise ValueError("invalid allocation geometry: " + path)
        for lo, hi in request["free_intervals"]:
            if not 0 <= lo < hi <= 2**64:
                raise ValueError("invalid allocation interval: " + path)

    def place(remaining, cursor):
        if not remaining:
            return {}
        for path in remaining:
            request = requests[path]
            size, quantum = request["size"], request["alignment"]
            for lo, hi in sorted(request["free_intervals"]):
                start = (max(lo, cursor) + quantum - 1) & -quantum
                end = start + size
                if end > hi:
                    continue
                tail = place([p for p in remaining if p != path], end)
                if tail is not None:
                    return {path: (start, end), **tail}
                break
        return None

    return place(sorted(requests), 0)
