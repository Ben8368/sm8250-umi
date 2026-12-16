# 固定 PD 充电长测（2026-12-15）

日期：2026-12-15
范围：小米 10 CSOT 0B 原生 fnOS、Linux 6.18.68，固定 USB PD 5 V / 3 A 真机长测。

北京时间 14:21:23–15:16:44，TCPM 进入 `SNK_READY` 后维持固定 5 V / 3 A 合约 3320.188 秒，直到拔下充电器。3005 条充电状态样本中，SOC 从 27% 升到 76%，电池温度 31–38°C。USB 输入电流中位数 2.48 A，峰值 2.98 A。该窗口未见掉线、重协商、硬重置或充电驱动报错。两次硬重置记录出现在接回电脑之后。用户确认本次长测通过。

私有原始日志保留在本地。TCPM 日志 SHA-256 为 `63390417666822b26c322294f6698355ccb551c490a8c07475dfc97acc975a1d`，内核日志 SHA-256 为 `b3ec07949b6fa7f178fc5dea9d95f7d241f9a1333589e68182cb855487d6c2dc`。

```umi-evidence
level: L3
claim: 指定小米 10 的固定 USB PD 5 V / 3 A 充电连续运行 3320.188 秒
result: PASS
date: 2026-12-15
environment: 小米 10 原生 fnOS，Linux 6.18.68-csot90-sm8250，有线 PD 充电器，接回电脑后通过 USB 有线连接收集日志
origin: local
repository: Ben8368/sm8250-umi
branch: codex/default-wired-charging
source_sha: 0b2fa2ea098267cae2af610a3c4114845e02e629
linux_sha: a3c82e3f4eda6662daba4bc5b67b4078cc76aa60
profile: csot-90
toolchain: aarch64-linux-gnu-gcc 13.3.0, GNU ld 2.42, GNU Make 4.3, DTC 1.7.0
config: .config SHA-256 85868fa01f4f6a91a70b4304ba9d96153de54bdbb2c354637a9dfdb11b5ea7de
device: Xiaomi 10 (Umi)
variant: CSOT 0B，原厂 DTBO index 11，SHA-256 47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9
authorization: 会话中用户操作充电器、报告长测结束、要求审阅日志并确认验收通过
artifact_sha256: e208ed251824364640d717481d978c6a199510f27ae8f39286b16492fe15686b
commands: 用户插拔充电器，接回电脑后通过 USB 有线连接收集当前内核与 TCPM 日志并分析时间戳和充电状态
exit: NOT APPLICABLE: 真机长测无独立测试进程，以 TCPM 合约和时间戳、充电状态样本及用户验收为依据
scope: 固定 PD 5 V / 3 A，SOC 27%→76%，电池 31–38°C，USB 输入电流中位数 2.48 A、峰值 2.98 A，rootfs raw SHA-256 4e2cc9de860444544805f9dead261896f5ff457402792ce6d80eb1cffe15178a
not_covered: 9 V 固定 PD、PPS、80% 停充、≤71% 复充、OTG、无线充电
```
