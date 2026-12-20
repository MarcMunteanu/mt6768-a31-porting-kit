"""Host lifecycle tests for the exact callback bodies staged by the importer."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from a31_66_ion_vmap import VMAP, transform

HARNESS = r"""
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stddef.h>
struct ops { int map_kernel; };
struct heap { struct ops *ops; };
struct ion_buffer { struct heap *heap; int lock; int refs; };
struct dma_buf { struct ion_buffer *priv; };
struct iosys_map { void *vaddr; };
static int error_code, gets, puts;
static int page;
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define PTR_ERR(p) ((int)(intptr_t)(p))
static void mutex_lock(int *lock) { assert(!*lock); *lock=1; }
static void mutex_unlock(int *lock) { assert(*lock); *lock=0; }
static void *ion_buffer_kmap_get(struct ion_buffer *buf) {
    assert(buf->lock);
    gets++;
    if (error_code) return (void *)(intptr_t)error_code;
    buf->refs++;
    return &page;
}
static void ion_buffer_kmap_put(struct ion_buffer *buf) {
    assert(buf->lock && buf->refs > 0);
    puts++;
    buf->refs--;
}
static void iosys_map_set_vaddr(struct iosys_map *map, void *v) { map->vaddr=v; }
static void iosys_map_clear(struct iosys_map *map) { map->vaddr=NULL; }
""" + VMAP + r"""
int main(void) {
    struct ops ops={0};
    struct heap heap={&ops};
    struct ion_buffer buf={&heap,0,0};
    struct dma_buf dma={&buf};
    struct iosys_map first={NULL}, second={NULL};
    assert(ion_dma_buf_vmap(&dma,&first)==-ENOTTY);
    assert(!gets && !puts && !buf.refs && !buf.lock && !first.vaddr);
    ops.map_kernel=1;
    int failures[]={-ENOMEM,-ENOTTY,-EINVAL};
    for (unsigned i=0;i<sizeof(failures)/sizeof(failures[0]);i++) {
        error_code=failures[i];
        assert(ion_dma_buf_vmap(&dma,&first)==failures[i]);
        assert(!buf.refs && !buf.lock && !first.vaddr && !puts);
    }
    error_code=0;
    assert(!ion_dma_buf_vmap(&dma,&first));
    assert(first.vaddr==&page && buf.refs==1 && !buf.lock);
    assert(!ion_dma_buf_vmap(&dma,&second));
    assert(second.vaddr==&page && buf.refs==2 && !buf.lock);
    ion_dma_buf_vunmap(&dma,&first);
    assert(!first.vaddr && second.vaddr==&page && buf.refs==1 && puts==1);
    ion_dma_buf_vunmap(&dma,&second);
    assert(!second.vaddr && !buf.refs && !buf.lock && puts==2);
    return 0;
}
"""


class IonVmapTest(unittest.TestCase):
    def test_lifetime_and_errors(self):
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / "vmap"
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-x", "c",
                            "-", "-o", str(binary)], input=HARNESS, text=True, check=True)
            subprocess.run([binary], check=True)

    def test_reject_unknown_or_already_transformed_source(self):
        for data in [b"", b"not the reviewed source", VMAP.encode()]:
            with self.subTest(data=data[:20]):
                self.assertRaises(ValueError, transform, data)


if __name__ == "__main__":
    unittest.main()

