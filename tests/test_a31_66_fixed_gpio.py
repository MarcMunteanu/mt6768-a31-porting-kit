import unittest
from tools import a31_66_fixed_gpio as tool

SOURCE = tool.INCLUDE + "\t\tgflags = GPIOD_OUT_LOW;\n" + tool.OLD + "\tcfg.ena_gpiod = gpiod_get_optional(x);\n"


class FixedGpioTests(unittest.TestCase):
    def test_marked_pins_keep_their_state_and_stay_shared(self):
        result = tool.transform(SOURCE)
        steps = ("GPIOD_OUT_LOW", '"skip-gpio-request"', "gflags = GPIOD_ASIS", tool.OLD, "gpiod_get_optional")
        places = [result.index(step) for step in steps]
        self.assertEqual(places, sorted(places))

    def test_unknown_or_patched_source_is_rejected(self):
        for source in ("", SOURCE + tool.OLD, tool.transform(SOURCE)):
            with self.assertRaises(ValueError):
                tool.transform(source)


if __name__ == "__main__":
    unittest.main()
