import tempfile
import unittest
from pathlib import Path
from tools import a31_66_disp as tool

DRIVER = (tool.ROOT / "disp_mgr/a31_disp_mgr.c").read_text(encoding="utf-8")
SCREEN = (tool.ROOT / "display/a31_lk_display.c").read_text(encoding="utf-8")


class DisplayManagerTests(unittest.TestCase):
    def test_twrp_does_not_get_the_devices(self):
        self.assertIn("static bool enable;", DRIVER)
        init = DRIVER[DRIVER.index("a31_mgr_init(void)"):]
        self.assertLess(init.index("if (!enable)"), init.index("misc_register"))

    def test_the_image_is_checked_before_it_is_read(self):
        show = DRIVER[DRIVER.index("static int a31_show("):]
        self.assertLess(show.index("a31_place("), show.index("a31_display_present("))

    def test_the_screen_is_published_when_it_is_ready(self):
        self.assertIn("smp_store_release(&a31_registered, a31);", SCREEN)
        self.assertIn("smp_load_acquire(&a31_registered)", SCREEN)

    def test_present_fences_follow_the_grid_of_the_vsync(self):
        grid = "div64_u64(now, FRAME_NS) * FRAME_NS"
        time = DRIVER[DRIVER.index("a31_signal_time(const"):DRIVER.index("static void a31_release(")]
        self.assertIn("fence->context != a31_present.context", time)
        self.assertIn(grid, time)
        self.assertIn("(div64_u64(ktime_get_ns(), FRAME_NS) + 1) * FRAME_NS", DRIVER)
        # Every fence goes through the function that picks the time.
        self.assertEqual(DRIVER.count("dma_fence_signal"), 1)

    def test_verify_needs_the_linked_driver(self):
        names = ("a31_display_present", "a31_mgr_ioctl", "a31_fb_ioctl")
        with tempfile.TemporaryDirectory() as directory:
            kernel = Path(directory)
            image = kernel / "arch/arm64/boot/Image"
            image.parent.mkdir(parents=True)
            image.write_bytes(b"a31_disp_mgr.enable\0")
            (kernel / "System.map").write_text("".join(f"0 T {name}\n" for name in names))
            tool.verify(kernel)
            image.write_bytes(b"")
            with self.assertRaises(ValueError):
                tool.verify(kernel)
            image.write_bytes(b"a31_disp_mgr.enable\0")
            (kernel / "System.map").write_text("0 T a31_mgr_ioctl\n")
            with self.assertRaises(ValueError):
                tool.verify(kernel)


if __name__ == "__main__":
    unittest.main()
