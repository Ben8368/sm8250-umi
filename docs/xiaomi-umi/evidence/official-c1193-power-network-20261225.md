# 官方 c1193 电源、驱动绑定与网络时序复验

日期：2026-12-25
范围：官方 c1193 RAM 启动的电源节点、PON/时钟绑定、显示探测和 USB 网络启动时序

2026-12-25 对 Xiaomi Mi 10 Umi 执行一次 RAM 启动验收。设备现已断开。
原始采样留在本机忽略目录 `out/umi-official-c1193-acceptance-20261225/`，不随 PR 提交。
本记录以该目录中的启动摘要、设备采样和内核/系统日志为依据；启动 ID 为
`10754696-a8c9-4c5a-9c40-b434952a0372`，运行内核为 `6.18.18.c1193-trim`。

候选槽摘要为 `f752b89d…c019a6`，模块归档 SHA-256 为 `b758393b…b69d6f3`，
网络 overlay SHA-256 为 `82488fe3…ead4229`。构建审计的 project revision 记录为
`f10cd4b0913e9513cff6fe608f5559274660e9cd`；该设备候选还包含其后工作树变更，
这些变更对应本分支提交 `a6f0e9d`。因此审计 revision 字段不能单独证明候选全部输入等同于
`a6f0e9d` 的干净树构建。官方内核源码 revision 未知；Linux Stable
`3318f10fa28986dc5767444de585e00369c4ace3` 只用于构建外置驱动。

## 观察结果

- **电量计：PASS。** `qcom-battery` 存在并返回电压、容量、温度和状态。
- **PM8150B 充电器：FAIL。** `qcom_pm8150b_charger` 模块已加载，但平台驱动目录没有绑定设备，
  `/sys/class/power_supply/` 没有 `pm8150b-charger` 节点。不能据此声称充电驱动可用。
- **PON：PASS（绑定范围）。** `qcom-pon` 已绑定 `c440000.spmi:pmic@0:pon@800`。
  本次未直接触发 reboot-mode/Fastboot，PON 重启原因功能仍 UNKNOWN。
- **GPU 与视频时钟：PASS（仅驱动绑定）。** `sm8250-gpucc` 和 `sm8250-videocc` 均有绑定设备。
  `dispcc_sm8250` 已加载但没有绑定设备。
- **显示/SMMU/Iris：FAIL / UNKNOWN。** `msm-mdss` 探测返回 `-22`；本次采样未证明显示可用。
  日志曾报告显示相关 SMMU 探测超时。`qcom-iris` 模块存在，但完整编解码器初始化及实际编解码
  未验收，记为 UNKNOWN。
- **网络启动延迟：FAIL。** `NetworkManager-wait-online.service` 等待约 60 秒后以状态 1 失败；
  `multi-user.target` 在 uptime 72.733 秒激活。网络采样中 USB 物理接口仍触发 DHCP 请求/重试，
  USB OVS 接口持有 `172.16.42.1/24`。静态 USB profile overlay 未消除重复 DHCP，也未解决启动等待。

## 设备清理状态

断开时尚未恢复验收期间替换的 c1193 模块目录、网络配置和 `/.umi-boot` 清单。
原件备份仍在设备 `/var/tmp/umi-c1193-acceptance-a6/`。因此本记录不声称设备已还原，
也不声称验收后系统处于原始启动状态。后续重新连接设备时，应先按该备份恢复并核对；
本次断连后不再尝试连接。

```umi-evidence
level: L3
claim: 官方 c1193 电源节点、PON/时钟绑定及 USB 网络启动时序复验
result: FAIL
date: 2026-12-25
environment: Xiaomi Umi RAM 启动，fnOS 用户态，USB NCM/ACM 与 SSH，Boot ID 10754696-a8c9-4c5a-9c40-b434952a0372
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-fnos-efi-slots
source_sha: a6f0e9db1455664f121e0708fc8ab659fd61b554
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: experimental-fnos-c1193，Umi CSOT，RAM EFI current
toolchain: 官方内核预编译 GCC 12.2.0；外置驱动 GCC 13.3.0；U-Boot GCC 13.3.0/ld 2.42
config: c1193 audit.json 记录 revision f10cd4b；候选包含至 a6f0e9d 的后续工作树变更；U-Boot config SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-25 对话中的用户真机验收授权
artifact_sha256: e3c4b739f94456c490e819f77d0a3c3991851b60a11e70a6e2a89aee16a7a173
commands: fastboot boot、SSH 设备采样、/sys/class/power_supply 与 platform driver 绑定检查、systemctl、journal 采集
exit: 0
scope: 单次 c1193 RAM 启动；节点存在性、驱动绑定和启动等待结果
not_covered: 充电电流/电池保护、PON reboot-mode、实际显示、SMMU 全链路、Iris 编解码、持久启动、OTA、设备改动恢复
```
