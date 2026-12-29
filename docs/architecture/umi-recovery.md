# Umi Recovery 安装设计

## 启动与职责

保留 U-Boot 的标准 ARM64 UEFI、USB EFI 和内部 EFI 启动入口。内置安装使用独立 Linux 内核与 initramfs，在 RAM 中运行 Recovery。U-Boot 加载并交接 Recovery，发行版层负责 ISO 解析、系统部署与启动槽生成。Recovery 必须能够在 fnOS 系统分区损坏时启动。其载荷位置、容量和 ABL/U-Boot 交接方式需实机验证，现有 userdata 中的槽不能作为唯一恢复入口。

## 安装输入

以用户提供的官方 ARM64 ISO 为只读输入。首个支持目标是来源锁中的 1.2.1011，核对 ISO 和 `trimfs.tgz` 的长度及 SHA-256。部署归档后还需生成匹配的 Umi 模块、initramfs、DTB 和 U-Boot 槽，保留官方内核版本。后续 ISO 版本须单独核对格式与适配。项目不分发 fnOS 专有用户态。

## 存储边界

常规安装只写已存在的系统分区。禁止写主备 GPT、保护 MBR、厂商分区、其他 LUN、Boot、DTBO 和用户数据卷。参考 256 GB / 4 KiB 设备的 64 GiB userdata 布局，其他布局须另行识别。设备名可变化，执行写入前需从真实分区表与设备拓扑解析目标，确认未挂载、无占用且与源介质和数据卷不同。检查原始主备 GPT 与边界，使用仅覆盖目标分区的写入接口并验证读回。布局不匹配时停止。

首次分区、缩分区、数据迁移和恢复出厂涉及额外写入，需独立设计与授权。常规重装不得自动执行这些操作。断电时保持 Recovery 可进入，未完成的目标系统不得被标记为可启动；重新安装或恢复需明确处理部分写入状态。

## 离线准备

在仓库根目录运行 `python3 distributions/fnos/recovery/prepare.py ISO GPT_JSON NEW_DIRECTORY`。输入为本地 ISO 和主 LUN 的 `sfdisk --json` 记录，输出目录必须不存在。工具校验锁定摘要，提取 `trimfs.tgz` 并生成逻辑布局计划。它不访问块设备，不写入系统分区。计划不能作为设备端写入授权。

`gpt_inspect.py WHOLE_DISK` 以只读方式检查 4 KiB 扇区的主备 GPT、保护 MBR、
分区表 CRC 和参考布局。Linux 块设备的容量与扇区大小从内核读取。该工具输出
布局计划，尚未接入 Recovery 写入流程。离线检查不能证明目标设备未挂载。

## 实施与验收

先实现离线 ISO 暂存和布局计划，再打包独立 Recovery。部署器须处理文件权限、所有权、链接和扩展属性，核对启动文件及模块。验证中断、空间不足、错误目标、源介质断开、写入读回、启动健康确认和重装保留数据。标准 UEFI 的 GRUB、GOP、USB Host 与外盘安装单独验证。当前离线计划只检查输入 JSON 的逻辑布局，无法证明物理 GPT 或真机写入安全。

## 只读启动原型

`distributions/fnos/recovery/build.py` 从带 `boot.json` 的 Umi EFI 槽校验 Image、initramfs 和 DTB，叠加只读诊断 init，生成按 4 KiB 对齐的 `recovery.bin` 和摘要清单。独立载荷占用名为 `recovery` 的分区起点，参考容量为 128 MiB。刷入会覆盖原内容，验收机有原厂内容时保留本地恢复副本。

在 Linux 构建环境中执行以下命令，输入和输出目录按本地文件替换。

```bash
python3 distributions/fnos/recovery/build.py build VERIFIED_SLOT NEW_BUNDLE
bash boot/loaders/u-boot/build.sh UBOOT_TAR BOOT_DONOR DTBO NEW_OUTPUT efi-recovery NEW_BUNDLE
```

`efi-recovery` 菜单提供 fnOS、Recovery 和标准 EFI 入口。未操作时尝试启动 fnOS。Recovery 命令只读取唯一匹配的分区，核对编入固件的三个载荷摘要后交给 EFI Stub。诊断 init 提供本地控制台及 USB ACM，选项 `1` 返回带内核版本和结束标记的块设备清单，选项 `2` 重启。实际验收状态见[能力表](../xiaomi-umi/capabilities.md)。

### 串口验收

用同一个 bundle 构建 `efi-recovery-serial`，以便分别采集 U-Boot 校验和 Linux 诊断回执。将项目 `recovery.bin` 刷入指定分区后正常重启。下次进入 Fastboot 时临时启动串口固件。连接 U-Boot ACM，发送 `run umi_recovery_boot`。EFI 交接后重新连接标识为 `UMI-EFI-RECOVERY` 的 Linux ACM，发送 `1` 并保存完整的 `UMI_EFI_RECOVERY/1` 清单，再发送 `2` 重启。

```bash
fastboot flash recovery BUNDLE/recovery.bin && fastboot reboot
# 下次进入 Fastboot 后运行
fastboot boot SERIAL_FIRMWARE/umi-serial.img
```

## 自动构建 7.3.y

Recovery 复用项目已有的 Umi CSOT Linux 7.3.y 适配。构建入口默认查询最新正式
Stable 标签，按原有内核补丁与配置构建同一版本的 Image、模块和 DTB，再生成匹配
的 initramfs。打包拒绝非 7.3.y CSOT Image。网络、编译或补丁检查失败时停止。
固件必须使用新生成的 bundle 重新编译，旧固件内的摘要不会自动改变。

```bash
bash distributions/fnos/recovery/build-kernel.sh MAIN_BOOT_IMG FIRMWARE_ROOT NEW_OUTPUT_DIR
bash boot/loaders/u-boot/build.sh UBOOT_TAR BOOT_DONOR DTBO NEW_FIRMWARE_DIR efi-recovery NEW_OUTPUT_DIR/bundle
```

`MAIN_BOOT_IMG` 使用项目锁定的基线 donor，`FIRMWARE_ROOT` 提供已核对来源的
`usr/lib/firmware/qcom/sm8250/a650_zap.mbn`。使用 Linux 原生文件系统，安装现有
Umi 内核构建依赖、交叉编译器、`unpack_bootimg`、`depmod` 和 initramfs 构建工具。
可用 `UMI_LINUX_SOURCE=stable-mirror` 选择项目支持的 Stable 镜像。
离线重放可提供 `UMI_LINUX_PIN` 和对应的 `KERNEL_BUNDLE`。输出记录实际 Linux
提交、有效配置、暂存源码清单和各载荷摘要。
