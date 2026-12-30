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
布局计划。设备端安装器独立从实际块设备校验分区表和独占访问。

全新设备可运行 `python3 -B distributions/fnos/recovery/gpt_inspect.py WHOLE_DISK --first-install`。
它检查主备 GPT，在参考 256 GB 布局上预览将末尾的 Android `userdata` 缩为 64 GiB，并报告
释放给独立数据卷的空间。实际初始化将替换 Android 用户数据，分区写入与掉电恢复需要单独验收。

## 安装介质与写入

在 Linux 原生文件系统上的私有目录，以 root 组装介质。按[官方内核构建](../xiaomi-umi/build.md#c1193)
准备 c1193 输出，运行 `prepare-umi-trial.py LINUX NEW_TRIAL` 组装配套槽工具。

```bash
python3 -B distributions/fnos/recovery/build-install-media.py \
  OFFICIAL_ISO C1193_OUTPUT TRIAL_BUNDLE FIRMWARE_TAR FIRMWARE_SHA256 NEW_MEDIA
# 或在同一次运行中从 ISO 提取并构建板级适配及启动槽工具
python3 -B distributions/fnos/recovery/build-install-media.py \
  OFFICIAL_ISO BSP_LINUX REFERENCE_SLOT FIRMWARE_TAR FIRMWARE_SHA256 NEW_MEDIA --build-bsp
```

输出 `rootfs.img` 和 `install.json`。组装复用原生镜像的所有权、ACL、扩展属性和
Btrfs 布局，以及官方内核、板级模块和稳定启动槽的发布流程。输出含专有用户态，应留在本地。
重装会替换系统根和其账号、应用配置。需保留时先备份或导出；独立数据分区保留原样。

使用含安装器的 Recovery，连接 USB ACM。先读取目标，再用返回的 PARTUUID 指定写入。
若识别到原厂整段 `userdata`，探测会报告计划中的系统与尾部容量，安装入口拒绝写入。

```bash
python3 -B distributions/fnos/recovery/send-install.py --port ACM_PORT
python3 -B distributions/fnos/recovery/send-install.py --port ACM_PORT --partuuid PARTUUID NEW_MEDIA
```

安装器只支持 256 GB Umi 的主 UFS LUN、4 KiB 扇区及编号 34 的 64 GiB `userdata`。
通过 sysfs 绑定实际分区节点，校验主备 GPT 后独占打开目标。检查新 Btrfs 双超级块后，
先将旧超级块置零并同步。写完主体并直接读回全部镜像字节，核对 SHA-256 和 GPT 后才提交双超级块。
传输中断时从 Recovery 重发整份介质。收到 `DONE` 后选择重启，核对 c1193、管理入口和原数据卷。
菜单固件默认启动 fnOS，系统启动命令返回时自动尝试一次经载荷摘要校验的 Recovery。
该入口不会自动写盘。安装中断后应重新传输完整介质。若已进入 Linux 后挂起，固件无法据此判断系统状态。
标准 UEFI 外盘安装独立验收。

## 保留数据重装复核

只在已导入的独立数据卷内准备专用测试目录及非空文件，记录文件所有者的实际读取结果。
将 [核对工具](../../tools/device/umi-volume-proof.py) 放在 Linux 端，重装前后分别执行
`python3 umi-volume-proof.py /vol1 umi-reinstall-test owner.bin sample.bin`。
将第一次输出的 JSON 保存在设备外。重装后重新导入同一卷，通过 `--compare BEFORE.json`
核对卷身份、文件内容、数字属主、权限与可见扩展属性，另以目标账号读回。工具不创建文件或导入卷。
ACL 字节相同不保证实际授权，用户账号、应用和 WebUI 的存储登记需分别复核。

### 重装后重新登记已有 ZFS 卷

以下流程限于[已测的单池、单数据集环境](../xiaomi-umi/evidence/umi-reliability-20261229.md)。
重装会清除系统分区内的池缓存和 fnOS 存储登记。安装器不应猜测数据盘归属或自动接管未识别的池。

1. 在重装前保存核对工具输出的池 GUID 和数据集 GUID，另用 `findmnt --mountpoint /vol1` 记录原挂载点，两份记录均保存在系统外。
2. 登录后先用 `zpool list -Hp -o name,guid` 及 `findmnt --mountpoint /vol1` 判断现状。
   已挂载的池直接核对，未导入时用 `zpool import` 查看候选。设备名可能跨启动变化。
3. 仅对已确认归属、处于 ONLINE 且未在其他系统使用的原池，运行
   `zpool import -N -o cachefile=none POOL_GUID`。这里的 POOL_GUID 替换为原数字标识。
   用 `zfs get -Hp -o name,property,value guid,mountpoint POOL_NAME` 核对原数据集与挂载点。
   身份不符、卷忙或要求强制导入时停止。不要格式化、重建池或批量修改权限。
4. 在 fnOS 存储空间管理中对已识别的原卷选择“去挂载”。核对卷和文件清单。
   对仅有该池、默认缓存缺失、系统已启用 zfs-import-cache 和 zfs-mount 的环境，
   用 `zpool set cachefile=/etc/zfs/zpool.cache POOL_NAME` 恢复系统导入缓存。
   POOL_NAME 使用前面确认的池名。不要覆盖其他池的已有配置。
5. 正常重启后检查上述服务、读写挂载、WebUI 存储状态、文件清单和实际账号的读回结果。

## Recovery 启动

`distributions/fnos/recovery/build.py` 从带 `boot.json` 的 Umi EFI 槽校验 Image、initramfs 和 DTB，叠加只读诊断 init，生成按 4 KiB 对齐的 `recovery.bin` 和摘要清单。独立载荷占用名为 `recovery` 的分区起点，参考容量为 128 MiB。刷入会覆盖原内容，验收机有原厂内容时保留本地恢复副本。

在 Linux 构建环境中执行以下命令，输入和输出目录按本地文件替换。

```bash
python3 distributions/fnos/recovery/build.py build VERIFIED_SLOT NEW_BUNDLE
bash boot/loaders/u-boot/build.sh UBOOT_TAR BOOT_DONOR DTBO NEW_OUTPUT efi-recovery NEW_BUNDLE
```

单独为已有槽启用安装器时，先运行 `bash distributions/fnos/recovery/build-installer.sh NEW_INSTALLER`，
再在 bundle 构建命令追加 `--installer NEW_INSTALLER`。需要图形菜单时，运行
`bash distributions/fnos/recovery/build-menu.sh NEW_MENU` 并追加 `--menu NEW_MENU`。
自动内核构建入口默认包含安装器和图形菜单。主机依赖见[图形菜单构建](../../boot/loaders/u-boot/README.md#触控与手机按键)。

本地菜单与 U-Boot 共用横屏布局。用音量键选择或翻页，用电源键查看清单、存储拓扑或返回。
本地重启需再按一次电源键确认，USB 安装会话期间禁用图形菜单重启。
图形菜单需要可用的 1080×2340 32 位帧缓冲、VT 和 evdev 按键，否则回退到文字控制台。
安装仍由 USB ACM 选项 `3` 启动。

`efi-recovery` 菜单提供 fnOS、Recovery 和标准 EFI 入口。未操作时尝试启动 fnOS。Recovery 命令只读取唯一匹配的分区，核对编入固件的三个载荷摘要后交给 EFI Stub。诊断 init 提供本地控制台及 USB ACM，选项 `1` 返回带内核版本和结束标记的块设备清单，选项 `2` 重启。实际验收状态见[能力表](../xiaomi-umi/capabilities.md)。

### 串口验收

用同一个 bundle 构建 `efi-recovery-serial`，以便分别采集 U-Boot 校验和 Linux 诊断回执。将项目 `recovery.bin` 刷入指定分区后正常重启。下次进入 Fastboot 时临时启动串口固件。连接 U-Boot ACM，发送 `run umi_recovery_boot`。EFI 交接后重新连接标识为 `UMI-EFI-RECOVERY` 的 Linux ACM，发送 `1` 并保存完整的 `UMI_EFI_RECOVERY/1` 清单，再发送 `2` 重启。

```bash
fastboot flash recovery BUNDLE/recovery.bin && fastboot reboot
# 下次进入 Fastboot 后运行
fastboot boot SERIAL_FIRMWARE/umi-serial.img
```

## 自动构建 7.3.y

Recovery 默认查询最新正式 Linux Stable 7.3.y 标签，按独立配置生成 `-csot-recovery`
的 Image 与 Umi DTB。UFS、Btrfs、USB ACM、基本充电与屏幕控制台使用内建驱动。
系统从包含静态 ARM64 BusyBox、Recovery init 及安装器的 initramfs 启动。
Wi-Fi、蓝牙、音视频、容器和 NAS 兼容栈均关闭。CSOT 屏幕仍使用 MSM DRM，
设备树禁用 Adreno 渲染节点。构建失败时停止，每次更新 Recovery 载荷都需配套重建 U-Boot。

```bash
bash distributions/fnos/recovery/build-kernel.sh MAIN_BOOT_IMG ARM64_BUSYBOX BUSYBOX_SHA256 NEW_OUTPUT_DIR
bash boot/loaders/u-boot/build.sh UBOOT_TAR BOOT_DONOR DTBO NEW_FIRMWARE_DIR efi-recovery NEW_OUTPUT_DIR/bundle
```

`MAIN_BOOT_IMG` 使用项目锁定的基线 donor，提供内核配置及 ABL 参考树。BusyBox 可从
受信软件源的 ARM64 静态包提取，记录包的版本、摘要和可执行文件摘要。所需 applet
为 cat、ln、mkdir、mount、readlink、reboot、rmdir、sh、sleep、uname。使用 Linux 原生文件系统、
现有 Umi 内核构建依赖、交叉编译器和 unpack_bootimg。
可用 `UMI_LINUX_SOURCE=stable-mirror` 选择项目支持的 Stable 镜像。
离线重放可提供 `UMI_LINUX_PIN` 和对应的 `KERNEL_BUNDLE`。输出记录实际 Linux
提交、有效配置、暂存源码清单、BusyBox 和各载荷摘要。
