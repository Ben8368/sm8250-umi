"""Stage the optional Umi ST touchscreen in the native CSOT build."""
from shutil import copy2
import subprocess

if os.environ.get('CSOT_TOUCH') == 'st-fts':
    # The match is SoC-specific, but only this board profile needs it today.
    patch = here.parents[3] / 'platforms/qualcomm/sm8250/kernel/patches/sm8250-6.18/0076-dma-qcom-gpi-add-sm8250-wrap1.patch'
    command = ['git', '-C', linux, 'apply']
    if subprocess.run([*command, '--reverse', '--check', '--', patch],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        gpi = linux / 'drivers/dma/qcom/gpi.c'
        if '"qcom,sm8250-gpi-dma-1"' in gpi.read_text(encoding='utf-8'):
            raise ValueError('Review the SM8250 GPI DMA match table before building ST FTS')
        subprocess.run([*command, '--', patch], check=True)
    drivers = linux / 'drivers/input/touchscreen'
    copy2(here / 'drivers/touch/umi-st-fts.c', drivers)
    append(drivers / 'Kconfig', '''
config TOUCHSCREEN_UMI_ST_FTS
	tristate "Xiaomi Mi 10 ST FTS touchscreen"
	depends on INPUT_TOUCHSCREEN && I2C && GPIOLIB && REGULATOR
	depends on ARCH_QCOM || COMPILE_TEST
''')
    append(drivers / 'Makefile', 'obj-$(CONFIG_TOUCHSCREEN_UMI_ST_FTS) += umi-st-fts.o')
    copy2(here / 'drivers/touch/umi-st-fts.dtsi', board)
    append(csot, '#include "umi-st-fts.dtsi"')
