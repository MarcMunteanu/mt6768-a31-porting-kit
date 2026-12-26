#!/usr/bin/env bash
# CPU frequency, voltage and temperature.
#   configure KERNEL | dtb DTB | verify KERNEL
# This checks compilation and wiring, not working hardware.
set -euo pipefail
here=$(cd "$(dirname "$0")/../kernel/a31-6.6" && pwd)
case "$1" in
  configure)
    dir="$2/drivers/cpufreq"
    cp "$here"/cpufreq/a31_* "$dir/"
    printf '\nobj-$(CONFIG_A31_CPUFREQ)\t+= a31_cpufreq.o a31_cpu_temp.o\n' >> "$dir/Makefile"
    # drivers/cpufreq/Kconfig includes this file inside its CPU_FREQ block.
    cat >> "$dir/Kconfig.arm" <<'K'

config A31_CPUFREQ
	bool "Galaxy A31 CPU frequency"
	depends on ARM64 && OF && COMMON_CLK && REGULATOR && THERMAL
K
    "$2/scripts/config" --file "$2/.config" -e CPU_FREQ -e A31_CPUFREQ
    make -C "$2" ARCH=arm64 LLVM=1 olddefconfig
    grep -qx CONFIG_A31_CPUFREQ=y "$2/.config"
    grep -qx CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL=y "$2/.config"
    ! grep -qE '^CONFIG_(CPUFREQ_DT|ARM_MEDIATEK_CPUFREQ|ARM_MEDIATEK_CPUFREQ_HW|MTK_THERMAL|MTK_LVTS_THERMAL|MTK_SVS)=' "$2/.config"
    # Fail in seconds here instead of at the end of the full build.
    make -C "$2" ARCH=arm64 LLVM=1 -j"$(nproc)" drivers/cpufreq/a31_cpufreq.o drivers/cpufreq/a31_cpu_temp.o
    ;;
  dtb)
    dtb=$2
    for pair in vproc11:buck_reg vproc12:buck_reg vsram_proc11:ldo_reg vsram_proc12:ldo_reg; do
      name=${pair%%:*}
      node=$(fdtget -t s "$dtb" /__symbols__ "mt_pmic_${name}_${pair#*:}")
      test "$(fdtget -t s "$dtb" "$node" regulator-name)" = "$name"
      # The highest factory voltage is 1.0875 V and the lowest one 0.65 V.
      test "$(fdtget -t u "$dtb" "$node" regulator-min-microvolt)" -le 650000
      test "$(fdtget -t u "$dtb" "$node" regulator-max-microvolt)" -ge 1093749
    done
    test "$(fdtget -t s "$dtb" /__symbols__ infracfg_ao)" = /infracfg_ao@10001000
    dtc -@ -I dts -O dtb -o "$dtb.cpufreq.dtbo" "$here/dts/a31-cpufreq.dts"
    fdtoverlay -i "$dtb" -o "$dtb.cpufreq" "$dtb.cpufreq.dtbo"
    test "$(fdtget -t s "$dtb.cpufreq" /a31-cpufreq compatible)" = luxury,a31-cpufreq
    infra=$(fdtget -t u "$dtb.cpufreq" /infracfg_ao@10001000 phandle)
    test "$(fdtget -t u "$dtb.cpufreq" /a31-cpufreq clocks)" = "$infra 10 $infra 33"
    mv "$dtb.cpufreq" "$dtb"
    rm "$dtb.cpufreq.dtbo"
    ;;
  verify)
    for symbol in a31_cpufreq_probe a31_cpufreq_target a31_cpu_temp_read; do
      grep -E "[[:space:]][tT][[:space:]]$symbol$" "$2/System.map"
    done
    ;;
  *) echo 'expected configure, dtb or verify' >&2; exit 2 ;;
esac
