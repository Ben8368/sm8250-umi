# 产品范围

## 身份与目标

SM8250-UMI 是面向小米 10（Umi）与高通骁龙 865（SM8250）的独立移动 Linux 板级支持项目：在 Linux Stable 6.18.y 上提供内核、DTB、引导和发行版适配，并保留可复现的来源与证据。

Linux Stable 7.3.y 的 CSOT generic、lab 和原生 fnOS 内核为迁移实验目标。三者使用 7.3 原生 Btrfs，原生 fnOS 加载独立 TRIM 兼容栈。正式支持以相应验收为准。

历史来源（FnNAS 派生结构、misaka-link/umi-linux 基线、Armbian、TRIM、LineageOS、colorgarden 等）是来源与依赖，不是现行入口，也不等于项目身份；清单与许可见 [NOTICE](../NOTICE.md)。

## MVP（取自既有文档，非新增承诺）

CSOT 面板、默认 profile `csot`、经 ABL 引导的原生 fnOS ARM64 镜像；每个新构建需独立验收。能力与限定环境见[能力表](xiaomi-umi/capabilities.md)。

## 非目标

- 不同步 FnNAS 上游，不维护迁移前的通用多板构建树。
- 不构建或刷写 ROM、XBL、ABL；不分发 fnOS 专有用户态、厂商固件或 donor 镜像。
- 不单独适配 Debian/Ubuntu：fnOS ARM64 基于 Debian，是本项目的 Debian 系路径。
- U-Boot 的 Umi Btrfs 与 EFI 路径为实验性。文件更新、多内核管理、自动回滚、
  FIT、extlinux 与 GRUB 集成仍待实现或验证，见[启动设计](architecture/umi-uboot-boot.md)。
- EDK2 UEFI 保持实验路径。ABL 原生路径继续维护。
- SMS 面板没有已验证的原生镜像。
- 其他 SoC 与机型不在范围内，新增须有自己的板级数据、DTS 与已测引导组合。
