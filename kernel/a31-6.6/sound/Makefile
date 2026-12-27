# SPDX-License-Identifier: GPL-2.0
# Sound of the A31: the pinned donor's MT6768 audio front end and MT6358 codec, and Samsung's SMA1303 speaker amplifier.
# tools/a31_66_sound.sh copies the sources next to this file. No DSP, no voice wake-up, no BT CVSD.
ccflags-y += -I$(DEVICE_MODULES_PATH)/drivers/misc/mediatek/include
ccflags-y += -I$(DEVICE_MODULES_PATH)/drivers/misc/mediatek/include/mt-plat
ccflags-y += -I$(DEVICE_MODULES_PATH)/drivers/misc/mediatek/include/spm
ccflags-y += -DCONFIG_SND_SOC_MTK_SRAM=1 -DCONFIG_SND_SOC_MTK_SMART_PHONE=1

obj-m += a31_snd_devices.o mt635x-efuse.o mt635x-auxadc.o
obj-m += mtk-afe-external.o snd-soc-mtk-common.o mtk-sp-spk-amp.o snd-soc-mt6358-a31.o sma1303.o snd-soc-mt6768-afe.o mt6768-mt6358.o

mtk-afe-external-y := mediatek/common/mtk-afe-external.o
snd-soc-mtk-common-y := $(addprefix mediatek/common/, mtk-afe-platform-driver.o mtk-afe-fe-dai.o mtk-mmap-ion.o \
	mtk-usb-offload-ops.o mtk-sram-manager.o mtk-sp-pcm-ops.o mtk-afe-debug.o)
mtk-sp-spk-amp-y := mediatek/common/mtk-sp-spk-amp.o
snd-soc-mt6358-a31-y := codecs/mt6358.o
sma1303-y := codecs/sma1303.o
snd-soc-mt6768-afe-y := $(addprefix mediatek/mt6768/, mt6768-afe-pcm.o mt6768-afe-clk.o mt6768-afe-gpio.o \
	mt6768-dai-adda.o mt6768-afe-control.o mt6768-dai-i2s.o mt6768-dai-hw-gain.o mt6768-dai-pcm.o \
	mt6768-dai-hostless.o mt6768-misc-control.o)
mt6768-mt6358-y := mediatek/mt6768/mt6768-mt6358.o

# The donor describes more PMIC registers than this kernel, under the same names.
CFLAGS_mt635x-auxadc.o := $(foreach chip, mt6357 mt6358 mt6359p, -include $(DEVICE_MODULES_PATH)/include/linux/mfd/$(chip)/registers.h) \
	-I$(DEVICE_MODULES_PATH)/include -DMT6359P_CHIP_ID=MT6359_CHIP_ID

CFLAGS_mediatek/mt6768/mt6768-afe-clk.o := -include $(src)/a31_snd_compat.h
