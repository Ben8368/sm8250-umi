"""Use the Linux NCI transport; no Android HAL or eSE reset."""
from shutil import copy2
import subprocess
import apply_nfc_port
import apply_geni_nack_diagnostics

# build.sh verifies HEAD and writes the selected Stable SHA to the marker.
# Reuse the imported stager's path, legacy-file and Kconfig checks.
apply_nfc_port.REVISION = linux_rev
apply_nfc_port.apply(linux, inputs)
# Retry only isolated write address NACKs, not ambiguous DMA/data failures.
if (work / 'kernel-source.tsv').read_text().split()[0].startswith('7.3.'):
    subprocess.run(['git', '-C', linux, 'apply',
                    here / 'drivers/nfc/geni-nack-7.3.patch'], check=True)
else:
    apply_geni_nack_diagnostics.apply(linux)
copy2(here / 'drivers/nfc/sn100t.dtsi', board)
append(csot, '#include "sn100t.dtsi"')
