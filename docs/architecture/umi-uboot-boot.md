# Umi U-Boot 启动设计

## 目标链路

```text
原厂 XBL → 原厂 ABL → boot 分区中的 U-Boot
                            ↓
userdata（Btrfs）
├── /.umi-boot/
│   ├── current.bin   当前启动清单
│   ├── previous.bin  上一个启动清单
│   └── kernels/<摘要>/  Image、initramfs、umi.dtb、boot.json
├── /lib/modules/
└── fnOS 根文件系统
```

保留原厂 XBL、ABL、GPT 和 DTBO 分区。U-Boot 从 Btrfs 读取文件，通过
Linux EFI Stub 交接内核，保留标准 UEFI 应用入口。直接加载 EFI 镜像可以
不依赖 ESP。当前没有建立物理 ESP。U-Boot 为识别到的 Btrfs 分区提供
Simple File System 协议，修正隐藏目录路径解析后，BootOrder 加载 EFI
示例已在真机通过。变量仅保存在内存中，重启后丢失。
EFI Secure Boot、认证变量与完整规范符合性均未验收。

## 标准 EFI 目标

内置 fnOS 安装由独立 RAM Recovery 执行。U-Boot 提供 Recovery 交接和标准 EFI 启动入口，存储写入策略见 [Recovery 设计](umi-recovery.md)。

`efi-media` 提供手动检查和选择标准 EFI 启动项的入口。构建与真机步骤见
[标准 EFI 介质](../../boot/loaders/u-boot/README.md#标准-efi-介质)。

- 保留 AArch64 PE/COFF EFI 应用与 Linux EFI Stub 的加载、启动和返回接口。
  为文件加载提供正确的设备路径及 Simple File System 协议。
- 验证 BootOrder、BootNext、Boot#### 和跨重启变量存储，设计变量更新的
  断电保护与访问控制。当前变量仅在 RAM 中有效。
- 验证标准可移动介质路径 `\EFI\BOOT\BOOTAA64.EFI` 和适用的 GPT
  ESP 发现流程。fnOS 的 Btrfs 文件路径由本项目配置，物理 ESP 可在需要
  通用安装盘时单独规划。当前不创建或复用设备分区。
- 分别验证 GRUB 等第三方 EFI 程序、内存映射、ExitBootServices 和运行时
  服务。Secure Boot 需独立建立密钥与签名策略并进行验收。

## 当前边界

[V6 真机记录](../xiaomi-umi/evidence/uboot-btrfs-v6-20261225.md)覆盖 UFS
和 Btrfs 只读访问。实验配置提供 `bootefi` 和 `booti`。
`efi-lab` 默认进入 USB ACM 手动诊断，`efi-persistent` 自动启动固定槽。
实验启动脚本校验三个文件的大小和 SHA-256。
[主机准备工具](../../boot/loaders/u-boot/prepare-slot.py)从锁定摘要的
原生 Boot 镜像提取 EFI Image、initramfs 和静态 DTB，生成启动配置。
静态 DTB 的运行时修订需单独处理。[真机验收](../xiaomi-umi/evidence/uboot-efi-persistent-20261225.md)
使用从原生运行时提取并清理的 DTB，通过 EFI Stub 启动 Linux。固定配置
实验镜像已写入 Boot 并重启成功，随后恢复原 Boot。
哈希校验提供完整性检查，启动配置的可信来源和签名策略仍需设计。

固定配置镜像把单槽大小、摘要和启动参数固化在 U-Boot。
[efi-slots 实验](../../boot/loaders/u-boot/README.md#efi-slots)另用磁盘清单，
默认只读校验 current，交接前校验失败时对 previous 独立校验一次。
每次自动启动最多调用一次 bootefi，返回后进入串口诊断。U-Boot 不自动
写盘或保存环境变量。EFI 应用及内存中的 BootOrder 加载已实测，持久变量、
通用自动发现和 GRUB 集成仍待验证或实现。

## 更新与恢复

Linux 离线发布工具只更新启动文件和两个清单。设备端 `umi_ota_trial.py` 已实现官方内核包到
EFI 候选槽的构建、暂存和健康确认逻辑，保留上一版本的 `/lib/modules/<版本>`。
2026-12-26 在一台 Umi 上通过 fnOS WebUI 完成 1.2.1011 → 1.2.1202，官方 c1275 包经 U-Boot
试启动并确认。首次暂存暴露原生镜像组装删除 c1193 headers 的问题。恢复头文件并调整 built-in
模块检测后，已安装的 c1275 包成功暂存并启动；完整新镜像复测、重复更新、冷启动、断电、空间不足、
并发更新、更新包失败和数据恢复仍需测试。

原 efi-slots 的[交接前回退](../xiaomi-umi/evidence/uboot-efi-fallback-20261225.md)无法处理内核挂起或用户态失败。
新实验配置 [efi-trial](../../boot/loaders/u-boot/README.md#efi-trial) 在原有两份清单之外使用 `trial.bin`。
Linux 通过 `umi-trial-memory.ko` 写入一次性保留页请求，U-Boot 消费带槽摘要的暖重启请求；
current 在确认前保持不变。断电丢失请求时仍走 current。该设计不依赖 EFI 变量或 GRUB。
2026-12-26 的 c1275 暖重启、服务健康检查和成功确认已通过真机试验，[记录](../xiaomi-umi/evidence/uboot-ota-trial-20261226.md)。
随后构造的无效 initramfs 和静态 PID 1 挂起候选均未获确认，后续启动回到原 current，且 previous 保持不变；挂起试验的串口未覆盖 U-Boot 阶段，复位原因未采集，不能据此确认硬件看门狗因果。
先前的候选启动与回退试验直接调用了队列和暂存脚本，未经过 fnOS WebUI/LiveUpdate。本次真实事务由 WebUI 安装 c1275 包，首次重启在暂存阶段被头文件缺失阻断，修复后由真实关机流程暂存同一已安装 release 并完成确认。postinst abort 阶段遗留队列也已修复并经 kernel postinst 的 run-parts 分发测试。失败候选的复位原因、冷启动与重复更新仍待验证。全程未写 Android Boot，Fastboot 仍作为原 Boot 救援路径保留。

## 验收顺序

1. 在明确含压缩 extent 的卷上读取并核对摘要，记录文件系统特性。
2. 在 RAM 临时启动中核对运行时 DTB 的内存、保留区和 `/chosen`，
   验证 UFS DMA 停止与 Linux 重新接管、EFI Stub 和根卷挂载。
3. 文件与启动配置准备完成后，将经验证的项目 U-Boot 镜像写入 Boot，
   重启并验证冷启动、服务状态及可恢复性。
4. 更新器与回滚机制实现后，分别验证多内核、断电、启动失败和成功确认。
