# SPDX-License-Identifier: GPL-2.0
# Sensors of the A31: the pinned donor's driver of the SCP (MT6768) and Samsung's sensor hub from the stock 4.14 kernel.
# tools/a31_66_sensors.sh copies and converts the sources next to this file, and writes shub.mk.
ccflags-y += -I$(src)/scp -I$(src)/scp/include
ccflags-y += -I$(DEVICE_MODULES_PATH)/drivers/misc/mediatek/include
ccflags-y += -I$(DEVICE_MODULES_PATH)/drivers/misc/mediatek/include/mt-plat
ccflags-y += -I$(DEVICE_MODULES_PATH)/drivers/misc/mediatek/include/spm
# Last, so that it adds the declarations of mtk_tinysys_ipi.h and hides no header of this kernel.
ccflags-y += -idirafter $(DEVICE_MODULES_PATH)/include
ccflags-y += -DCONFIG_MTK_TINYSYS_SCP_SUPPORT=1 -DCONFIG_MTK_TINYSYS_SCP_CM4_SUPPORT=1 -DCONFIG_MTK_TINYSYS_SCP_LOGGER_SUPPORT=1
ccflags-y += -DCONFIG_SHUB=1 -DCONFIG_SHUB_MODULE=1 -DCONFIG_SHUB_MTK=1 -DCONFIG_SHUB_AP_STATUS_CMD=1
# Both sources print sizes with %d.
ccflags-y += -Wno-error -Wno-format

obj-m += scp.o sensor_core.o shub.o

scp-y := scp/a31_scp_clock.o scp/scp_awake.o scp/scp_feature_table.o
scp-y += $(addprefix scp/v01/, scp_helper.o scp_excep.o scp_ipi.o scp_irq.o scp_logger.o scp_l1c.o scp_scpctl.o)
sensor_core-y := sensorhub/utility/sensor_core.o

include $(src)/shub.mk
