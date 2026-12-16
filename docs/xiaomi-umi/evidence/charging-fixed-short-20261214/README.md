# Fixed wired charging short test — 2026-12-14

日期：2026-12-14
范围：Umi 原生有线充电的限定 180 秒真机短测；不覆盖 PD 合约、停充阈值、OTG 或无线充电。

## Result

On the Xiaomi Umi with the native `csot-90` kernel and matching fnOS rootfs, the PM8150B wired input and charge policy stayed enabled for a continuous 180.590-second observation. Across 172 roughly one-second samples, `input=1`, `present=1`, `enabled=1`, `owner=1` (wired), `health=1`, and `rc=0`; SOC rose from 7% to 8%, with battery temperature between 33°C and 34°C. The journal continued beyond the short-test window; its last sample at boot time 415.283 seconds still showed charging enabled and SOC 9%.

The battery-current field was positive in 162 of 172 samples and negative in 10. One early sample at 24.392 seconds read −1.210 A and 3.532 V; the next sample returned to 3.726 V and positive current. This brief excursion is retained as a follow-up observation for the long test.

This passes only the short wired-input and net-charge smoke check. The log does not expose a negotiated USB-PD PDO or USB input voltage/current. The configured `icl_ua` and `fcc_ua` values are limits, and `vbat_uv` is battery voltage. The 80% stop, ≤71% resume, long-duration thermal behavior, OTG, PPS, and wireless paths were not exercised.

The private serial capture is not included in the repository. Its kernel-journal SHA-256 is `fce15227f2ca4ddb31094b89e4dc1aee64d20088760c7e4a39f95c426189d945`.

```umi-evidence
level: L3
claim: Umi fixed-wired charging smoke check observed continuous wired input, enabled charge policy and SOC increase over at least 180 seconds
result: PASS
date: 2026-12-14
environment: Xiaomi Umi running Linux 6.18.67-csot90-sm8250 with the matching native fnOS rootfs; host-side USB ACM kernel-journal capture
origin: local
repository: Ben8368/sm8250-umi
branch: codex/default-wired-charging
source_sha: fbd8aba029e24999ced1accf5f2b69a499537195
linux_sha: 18432203ad73e7a43af5a25973d8c8f0746a8121
profile: csot-90
toolchain: aarch64-linux-gnu-gcc 13.3.0; GNU ld 2.42; GNU Make 4.3; DTC 1.7.0
config: Local debug kernel .config SHA-256 CAA8C203D877FBD9D117FAC850CDEECF8777414BA52098091A400F4A8CD8FBBF
device: Xiaomi 10 (Umi)
variant: CSOT panel ID 0B; stock DTBO index 11, SHA-256 47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9
authorization: The user stated in this conversation that the charger was connected and the short test completed; the preceding full-image device write was separately authorized in the charging task.
artifact_sha256: 30e1a1e24f64144c8654631e0f90e850f0dd619e047520229f0b447901a5996f
commands: Operator-connected PD charger; passively captured the current-boot journal over USB ACM with tools/device/capture-usb-console.py; no target shell commands during the measurement
exit: NOT APPLICABLE: the physical short test has no executable test-command exit code; PASS is based on 172 consecutive timestamped power-policy records spanning 180.590 seconds with input, present, enabled and health asserted, rc=0, and SOC increasing from 7% to 8%. The capture process is a logger, not the charge test.
scope: Boot image SHA-256 30e1a1e24f64144c8654631e0f90e850f0dd619e047520229f0b447901a5996f with rootfs raw image SHA-256 7611a7336ea202f0f7f97f09cfe43bb97d6ae8f671ee148341cc11fc5d49f252; 172 samples from monotonic 10.791759 s to 191.382238 s; SOC 7% to 8%; temperature 33–34°C; private capture SHA-256 fce15227f2ca4ddb31094b89e4dc1aee64d20088760c7e4a39f95c426189d945
not_covered: Negotiated PDO and USB input voltage/current; charge cutoff at 80% and resume at or below 71%; long-duration thermal behavior; OTG; PPS; wireless RX/TX
```
