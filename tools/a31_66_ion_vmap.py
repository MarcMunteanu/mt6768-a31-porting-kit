"""Adapt the locked A31 ION exporter virtual mapping callbacks for Linux 6.6.

This transformation does not provide a complete ION forward-port.
"""
import argparse
import difflib
import hashlib
from pathlib import Path

SHA256 = "40e0f0f88cb6c425eaa9ea4a6a2ad852d1fcebcae62c639daca7520485b2f22c"
VMAP = """static int ion_dma_buf_vmap(struct dma_buf *dmabuf, struct iosys_map *map)
{
	struct ion_buffer *buffer = dmabuf->priv;
	void *vaddr;

	if (!buffer->heap->ops->map_kernel)
		return -ENOTTY;

	mutex_lock(&buffer->lock);
	vaddr = ion_buffer_kmap_get(buffer);
	mutex_unlock(&buffer->lock);
	if (IS_ERR(vaddr))
		return PTR_ERR(vaddr);

	iosys_map_set_vaddr(map, vaddr);
	return 0;
}

static void ion_dma_buf_vunmap(struct dma_buf *dmabuf, struct iosys_map *map)
{
	struct ion_buffer *buffer = dmabuf->priv;

	mutex_lock(&buffer->lock);
	ion_buffer_kmap_put(buffer);
	mutex_unlock(&buffer->lock);
	iosys_map_clear(map);
}

"""
OLD_OPS = """\t.map_atomic = ion_dma_buf_kmap,
	.unmap_atomic = ion_dma_buf_kunmap,
	.map = ion_dma_buf_kmap,
	.unmap = ion_dma_buf_kunmap,
"""


def transform(data):
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("unreviewed stock ION core")
    source = data.decode()
    start = source.index("static void *ion_dma_buf_kmap(")
    end = source.index("#ifdef MTK_ION_DMABUF_SUPPORT", start)
    if source[start:end].count("static ") != 2 or source.count(OLD_OPS) != 1:
        raise ValueError("ION mapping callbacks changed")
    result = source[:start] + VMAP + source[end:]
    result = result.replace(OLD_OPS, "\t.vmap = ion_dma_buf_vmap,\n\t.vunmap = ion_dma_buf_vunmap,\n")
    anchor = "#include <linux/dma-buf.h>\n"
    if result.count(anchor) != 1:
        raise ValueError("ION DMA-BUF include changed")
    return result.replace(anchor, anchor + "#include <linux/iosys-map.h>\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("patch", type=Path)
    args = parser.parse_args()
    original = args.source.read_bytes()
    result = transform(original)
    args.patch.write_text("".join(difflib.unified_diff(
        original.decode().splitlines(True), result.splitlines(True),
        "a/drivers/staging/android/ion/ion.c", "b/drivers/staging/android/ion/ion.c")))
    args.source.write_text(result)

