# Umi wireless RX lab path

The main project previously had USB-C PD/PPS support but no RX1619 receiver, LN8282 divider, or wireless input arbitration path. This lab-only port adds those pieces to the board source snapshot. The receiver driver reports power-good, voltage, current, temperature and mailbox events through the kernel power-supply interface. The board charger code adds USB-C/wireless source ownership checks and optional guarded RX policies.

The profile is off by default. It is available only with `CSOT_LAB=1`; release image assembly rejects the board-lab kernel. Select one profile explicitly when building:

| `CSOT_RX_PROFILE` | Included path | Battery charging |
|---|---|---|
| `off` | No wireless RX nodes or drivers | Unchanged lab wired path |
| `observe` | RX1619 telemetry and DT | Disabled by the RX policy |
| `link` | RX mailbox negotiation and wired-attach sleep interlock | Disabled |
| `epp` | Link plus guarded LN8282 divider and thermal input policy | Disabled; RX may supply the system input |
| `buck` | EPP plus the SMB5 buck acceptance state machine | Explicitly enabled for lab acceptance; not hardware-qualified |

For example, `CSOT_LAB=1 CSOT_RX_PROFILE=observe` selects the read-only receiver path. `link`, `epp`, and especially `buck` are progressively more active experimental profiles. The build stamps the selected profile and hashes the wireless RX source inputs into `csot-out/`.

The `buck` profile holds the wired BQ25970 off. Use `off` to exercise wired PPS with its own hardware protection and watchdog. Before qualifying `buck`, measure current, thermal shutdown, wired/wireless handoff and reverse-current isolation on the target. See the [build guide](../../../../../docs/xiaomi-umi/build.md) for RAM image assembly and the [capability table](../../../../../docs/xiaomi-umi/capabilities.md) for verification status.

## Charging source comparison

Compared against [LineageOS 23.2 Umi](https://github.com/LineageOS/android_kernel_xiaomi_sm8250/tree/71b13e62f057a649b77fe4062feb73ee72ad609c) and [Xiaomi MiCode `umi-q-oss`](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/tree/db67ca6001320efc1f945c270635434fc403a9d4). The board wiring comes from LOS `umi-sm8250.dtsi` and `umi-pinctrl.dtsi`. MiCode supplies an independent driver reference. The Umi board DTS was unavailable in that snapshot.

| Path | Downstream references | Lab implementation and remaining scope |
|---|---|---|
| Fixed PD | Both `qpnp-pdphy.c` implementations use the PM8150B RX size and buffer handoff and distinguish signal TX. LOS `qpnp-smb5.c` / `smb5-lib.c` program USB input limits and adapter allowance. | Linux TCPM uses 5 V attach and guarded 9 V selection with SMB5 readback; the staged PHY retains signal TX completion and rejects malformed RX. Sink only; verify contracts, hard reset and thermal recovery on device. |
| Wired PPS | Both `bq2597x_charger.c` / `pd_policy_manager.c` use APDO selection, 2:1 conversion, taper and fallback. LOS gives I²C15 `0x66` and TLMM68. | Uses TCPM and BQ with exclusive SMB5 ownership, a 30 s hardware watchdog and guarded fixed fallback. Downstream calibration, FFC and disabled-protection flags were excluded. Verify real watchdog expiry, IRQ, thermal scale and recovery. |
| RX identity / status | Both `rx1619.c` use `0x09` and `0x0b` for voltage and current in RX and TX. LOS lists RX1619 `0x61`, P9415 `0x3b` and RX1619 trim `0x67` on I²C16. RX1619 and P9415 share TLMM155/157 and PM8150B GPIO7. | Binds only RX1619. An observed power-good epoch change invalidates telemetry, and pending threaded IRQs are drained before accepting a sample; an edge the GPIO controller never latches remains outside the driver's proof. The shared mailbox code compiles TX-ID preselection only in `buck`. `observe` holds both charging paths off. P9415 and trim require verified variant selection and separate drivers or bindings. |
| RX power path | Both `ln8282.c` have forward and reverse modes. LOS uses `0x55` and routes wireless through SMB5 USBIN via TLMM82/152/153/78, with a separate PM8150B GPIO1 pump request. | Enables a guarded forward divider and an optional SMB5 buck path. The wireless pump line defaults low. LN8282 GPIO156/158, alternate receiver, vendor 15 V / FFC, and TX remain outside this lab path. GPIO and register readback cannot establish physical isolation. |

Driver and binding sources retain their SPDX and copyright notices. No MiCode source or firmware is imported by this comparison.
