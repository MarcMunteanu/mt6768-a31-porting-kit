#!/usr/bin/env python3
"""Prepare the A31's speaker amplifier for Linux 6.6.

Converts Samsung's 4.14 sma1303.c from snd_soc_codec to snd_soc_component (names, limits and register values stay the
same) and teaches the pinned donor's speaker code and sound card about this amplifier. Every replacement must match
exactly, so a changed source stops the build.
"""
import re
import sys
from pathlib import Path


def once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"expected once, found {text.count(old)} times: {old[:70]!r}")
    return text.replace(old, new)


def amplifier(text):
    text = once(text, "static int sma1303_remove(struct snd_soc_codec *codec)", "static void sma1303_remove(struct snd_soc_codec *codec)")
    text = once(text, "\tsma1303_set_bias_level(codec, SND_SOC_BIAS_OFF);\n\n\treturn 0;\n}", "\tsma1303_set_bias_level(codec, SND_SOC_BIAS_OFF);\n}")
    start = text.index("static const struct snd_soc_codec_driver soc_codec_dev_sma1303 = {")
    end = text.index("\n};", start)
    body = text[start:end]
    body = once(body, "struct snd_soc_codec_driver", "struct snd_soc_component_driver")
    body = once(body, "\t.component_driver = {\n", "")
    body = once(body, "\t},\n\t.idle_bias_off = true,", "\t.idle_bias_on = 0,\n\t.use_pmdown_time = 1,\n\t.endianness = 1,")
    text = text[:start] + body.replace("\n\t\t.", "\n\t.") + text[end:]
    text = once(text, "static int sma1303_dai_digital_mute(struct snd_soc_dai *dai, int mute)",
                "static int sma1303_dai_mute_stream(struct snd_soc_dai *dai, int mute, int stream)")
    text = once(text, ".digital_mute = sma1303_dai_digital_mute,", ".mute_stream = sma1303_dai_mute_stream,\n\t.no_capture_mute = 1,")
    for old, new in (("snd_soc_register_codec", "snd_soc_register_component"),
                     ("snd_soc_unregister_codec", "snd_soc_unregister_component"),
                     ("snd_soc_codec_get_drvdata", "snd_soc_component_get_drvdata"),
                     ("snd_soc_kcontrol_codec", "snd_soc_kcontrol_component"),
                     ("snd_soc_dapm_to_codec", "snd_soc_dapm_to_component"),
                     ("snd_soc_codec_get_dapm", "snd_soc_component_get_dapm")):
        text = re.sub(rf"\b{old}\b", new, text)
    text = text.replace("dai->codec", "dai->component").replace("codec->component.", "codec->")
    text = re.sub(r"\bstruct snd_soc_codec\b", "struct snd_soc_component", text)
    if re.search(r"\bsnd_soc_codec", text):
        raise SystemExit("sma1303.c still uses snd_soc_codec")
    # The 4.14 speaker code owned the I2C driver. Here the amplifier has its own, and tells the speaker code its type.
    text = once(text, "int sma1303_i2c_probe(struct i2c_client *client,\n\t\t\t\tconst struct i2c_device_id *id)", "static int sma1303_i2c_probe(struct i2c_client *client)")
    text = once(text, "\tsma1303->devtype = id->driver_data;", "\tsma1303->devtype = SMA1303;")
    # Without an answer from the chip there must be no sound card that thinks it has a speaker.
    text = once(text, "\t\t/* devm_kfree(&client->dev, sma1303);\n\t\t * return -ENODEV;\n\t\t */", "\t\treturn ret ?: -ENODEV;")
    text = once(text, "\t\tsma1303->attr_grp = NULL;\n\t}\n\n\treturn ret;", "\t\tsma1303->attr_grp = NULL;\n\t}\n\n\tmtk_spk_set_type(MTK_SPK_SILICON_SM1303);\n\treturn 0;")
    start = text.index("int sma1303_i2c_remove(struct i2c_client *client)")
    end = text.index("\n}\n", start) + 3
    text = text[:start] + """static void sma1303_i2c_remove(struct i2c_client *client)
{
	struct sma1303_priv *sma1303 = i2c_get_clientdata(client);

	mtk_spk_set_type(MTK_SPK_NOT_SMARTPA);
	if (sma1303->attr_grp)
		sysfs_remove_group(sma1303->kobj, sma1303->attr_grp);
	snd_soc_unregister_component(&client->dev);
	cancel_delayed_work_sync(&sma1303->check_fault_work);
}
""" + text[end:]
    text = once(text, "/*\n * register amp i2c driver at mtk common spk amp driver\n */\n#if 0\n", "")
    text = once(text, "module_exit(sma1303_exit);\n#endif\n", "module_exit(sma1303_exit);\n")
    return once(text, '#include "sma1303.h"\n', '#include "sma1303.h"\n#include "../mediatek/common/mtk-sp-spk-amp.h"\n')


def speaker_header(text):
    text = once(text, "\tMTK_SPK_MEDIATEK_MT6660,\n", "\tMTK_SPK_MEDIATEK_MT6660,\n\tMTK_SPK_SILICON_SM1303,\n")
    return once(text, '#define MTK_SPK_FOURSEMI_FS16XX_STR', '#define MTK_SPK_SILICON_SM1303_STR "MTK_SPK_SILICON_SM1303"\n#define MTK_SPK_FOURSEMI_FS16XX_STR')


def card(text):
    # The control's text must have the position of the type: Android reads it to know that there is an amplifier.
    text = once(text, "\t\t\t\t\t\t  MTK_SPK_FOURSEMI_FS16XX_STR};", "\t\t\t\t\t\t  MTK_SPK_SILICON_SM1303_STR};")
    # The amplifier takes 16 or 24 bits. With it, 4.14 leaves the I2S format as the stream has it instead of forcing 32.
    fixup = "\t\t.be_hw_params_fixup = mt6768_i2s_hw_params_fixup,\n"
    if text.count(fixup) != 4:
        raise SystemExit("unexpected I2S links in mt6768-mt6358.c")
    text = text.replace(fixup, "")
    start = text.index("static int mt6768_i2s_hw_params_fixup(")
    end = text.index("\n}\n", start) + 4
    text = text[:start] + text[end:]
    if "mt6768_i2s_hw_params_fixup" in text:
        raise SystemExit("mt6768-mt6358.c still forces the I2S format")
    # Samsung's device tree has no "mediatek,speaker-codec" node; the 4.14 code named the amplifier instead.
    call = """			ret = snd_soc_of_get_dai_link_codecs(
						&pdev->dev, spk_node, dai_link);
"""
    if text.count(call) != 2:
        raise SystemExit("unexpected speaker links in mt6768-mt6358.c")
    text = text.replace(call, "\t\t\tret = a31_speaker_link(dai_link);\n")
    return once(text, "static int mt6768_mt6358_dev_probe(struct platform_device *pdev)\n{\n", """static int a31_speaker_link(struct snd_soc_dai_link *dai_link)
{
	struct device_node *node = of_find_compatible_node(NULL, NULL, "siliconmitus,sma1303");

	if (!node)
		return -ENODEV;
	/* The card keeps the node as long as the module is loaded. */
	dai_link->codecs->name = NULL;
	dai_link->codecs->of_node = node;
	dai_link->codecs->dai_name = "sma1303-amplifier";
	return 0;
}

static int mt6768_mt6358_dev_probe(struct platform_device *pdev)
{
""")


def main():
    stock, tree = Path(sys.argv[1]), Path(sys.argv[2])
    (tree / "codecs/sma1303.c").write_text(amplifier((stock / "sma1303.c").read_text()))
    header = re.sub(r"extern int sma1303_i2c_\w+\([^;]*;\n", "", (stock / "sma1303.h").read_text())
    (tree / "codecs/sma1303.h").write_text(header)
    header = tree / "mediatek/common/mtk-sp-spk-amp.h"
    header.write_text(speaker_header(header.read_text()))
    machine = tree / "mediatek/mt6768/mt6768-mt6358.c"
    machine.write_text(card(machine.read_text()))


if __name__ == "__main__":
    main()
