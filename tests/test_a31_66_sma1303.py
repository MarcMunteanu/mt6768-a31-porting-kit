import unittest

from tools import a31_66_sma1303 as sma1303

FIXUP = """static int mt6768_i2s_hw_params_fixup(struct snd_soc_pcm_runtime *rtd,
				      struct snd_pcm_hw_params *params)
{
	params_set_format(params, SNDRV_PCM_FORMAT_S32_LE);
	return 0;
}

"""
LINK = "\t{\n\t\t.name = \"I2S\",\n\t\t.be_hw_params_fixup = mt6768_i2s_hw_params_fixup,\n\t},\n"
CALL = "\t\t\tret = snd_soc_of_get_dai_link_codecs(\n\t\t\t\t\t\t&pdev->dev, spk_node, dai_link);\n"
CARD = ("\t\t\t\t\t\t  MTK_SPK_FOURSEMI_FS16XX_STR};\n" + FIXUP + "static int next;\n" + LINK * 4 +
        "static int mt6768_mt6358_dev_probe(struct platform_device *pdev)\n{\n" + CALL * 2 + "}\n")


class CardTest(unittest.TestCase):
    def test_i2s_format_is_not_forced(self):
        text = sma1303.card(CARD)
        self.assertNotIn("mt6768_i2s_hw_params_fixup", text)
        self.assertNotIn("S32_LE", text)
        self.assertIn("static int next;\n", text)
        self.assertEqual(text.count('.name = "I2S"'), 4)
        self.assertEqual(text.count("ret = a31_speaker_link(dai_link);"), 2)

    def test_changed_source_stops(self):
        with self.assertRaises(SystemExit):
            sma1303.card(CARD.replace(LINK, "", 1))


if __name__ == "__main__":
    unittest.main()
