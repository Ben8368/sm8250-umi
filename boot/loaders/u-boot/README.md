# Umi CSOT 临时串口探针

目标是让 ABL 在 RAM 中启动 U-Boot，通过 USB ACM 手动枚举 UFS 并只读检查 Btrfs。只适用于 Xiaomi Mi 10 CSOT。该探针保留交互式 shell，操作范围限于下方诊断命令。

## 构建

在 Linux 干净工作目录使用 [U-Boot 锁](source-lock.json) 指向的 codeload 归档、[历史 donor](../../../devices/xiaomi/umi/boot/abl/baseline/donor.sh) 和本地匹配的 DTBO。构建脚本校验三份输入。需要 Bash、GNU Make、patch、主机 GCC、AArch64 GNU 交叉工具链、flex、bison、Python 3、dtc、xxd、OpenSSL 和 GnuTLS 开发包。

```bash
bash boot/loaders/u-boot/build.sh u-boot.tar.gz boot-donor.img dtbo.img out/umi-serial
```

脚本从 qcom_defconfig 和 qcom-phone.config 生成配置，在临时副本中移除上游缺少的充电和电量计引用。它复用 ABL 锚点隔离、全表 DTBO 预检和 Android v2 打包器。输出目录保留源码、配置、软件包版本、摘要和镜像。第三方源码沿用上游文件声明，补丁仅供本地诊断。

## SM8250 互连与供电

[互连驱动](sm8250-ufs.c) 只描述 UFS 使用的两条路径。节点宽度、通道、BCM 归属和 PM8150L 类型依据[锁定的 Linux 参考](linux-reference.json)，遵循 GPL-2.0-only。使用 U-Boot 的 RPMh 后端和原有峰值请求。补丁为 PM8150L 补充 BOB 和 SMPS8，沿用板级供电连接与现有电压约束。

首次执行 `ufs init` 时先记录 `UFS ICC` 的两个路径名和返回值、`UFS supply` 的父电源名称、`UFS power` 的三路使能结果。驱动请求返回 0 只说明软件调用成功。出现 `Device not present` 时保留同次的 HCS、IS 和 UICARG2，重试前先保存日志，避免第二次控制器使能失败掩盖首个错误。

## SM8250 PHY 与 UniPro 时钟

第三版现场回读发现 GCC 的 UFS 参考时钟门控关闭。链路补丁启用设备树声明的 `qref`，按板级固定约束请求 PHY 和 PLL 电源，并读取 UFS OPP 表配置 UniPro 时钟。GCC 频率表依据[锁定的 Linux 参考](linux-reference.json)。请求成功无法证明物理电压或时钟频率已经达到目标。

PHY 供电日志将 PMIC 当前状态记为 `was_enabled`，仅把本次成功增加的 enable vote 记为 `acquired_vote=1`。初始化失败时只按相反顺序释放本次取得的 vote；预先已启用的供电保持原状态。

补丁记录设备复位调用结果和 DME_LINK_STARTUP 的结果码。现有复位脉冲与释放延时保持 10 µs，与 Linux Qualcomm 驱动一致。编译后可在 Linux 使用 `python3 boot/loaders/u-boot/test-link.py /path/to/umi.dtb` 检查 PHY 时钟、固定供电、OPP 及三个错误夹具。

## 参考时钟与物理分区读取

[参考时钟补丁](ufs-ref-readonly.patch)为 SM8250 选择 RPMh 时钟驱动，按上游的二分频描述返回 CXO 标称频率。UFS 仅查询 `bRefClkFreq` 并比较，不更新设备属性。标称频率来自设备树与驱动配置，未进行物理测量。

诊断配置关闭 FAT、ext4 的写入支持和 SCSI 块写入。可用 `part list scsi 0` 查看 GPT 类型，用 `fstype scsi 0:d` 和 `fatls scsi 0:d /` 检查已识别的 FAT。分区编号按十六进制输入，实际编号以本次分区表为准。EFI System 类型和 FAT 根目录内容均需核对，未发现 ESP 时停止，不创建分区。

## 串口复测

目标手机在 Fastboot 时，执行 `fastboot boot out/umi-serial/umi-serial.img`。打开新出现的 USB ACM 端口，115200 8N1，启用 DTR，按回车。ACM 初始化会等待主机打开端口。启动环境只运行 `run serial_gadget`。补丁移除板级提前扫描及 SCSI 块写入、擦除回调，配置关闭 UMS、Fastboot、DFU、自动启动菜单及持久环境。UFS 初始化仍会改变硬件和 DMA 状态。

```text
version
printenv bootcmd
ufs init
scsi scan
scsi info
part list scsi 0
```

逐条执行并保存回显。初始化失败时先记录首个错误。仅在扫描列出设备后按实际编号读取分区表，确认 UFS LUN 与分区内容。空提示符和单独的 Fastboot OKAY 均不足以证明读盘。结束时用 `reset` 重启，保留本机日志。

## V6 Btrfs 只读探针

配置启用 Btrfs、Zstd、通用文件读取、子卷列表及 CRC32，关闭 booti。
构建检查验证最终配置与命令符号，沿用 SCSI 写入禁用及 DTBO 全表预检。
读取文件会写入 RAM。UFS 初始化仍会改变控制器与 DMA 状态。

完成 `ufs init`、`scsi scan` 和 `part list scsi 0` 后，按本次 GPT 中的
userdata 分区选择设备和编号。参考机的第 34 项写作 `0:22`。执行并保留输出。

```text
fstype scsi 0:22
btrsubvol scsi 0:22
ls scsi 0:22 /
ls scsi 0:22 /etc
ls scsi 0:22 /lib/modules
```

选择现有的小文件和大文件，确认大小及安全的空闲 RAM 地址后，用
`load scsi 0:22 <addr> <path>` 读入 RAM，随后执行 `crc32 <addr> ${filesize}`。
与 Linux 对同一文件计算的 CRC32 比较。压缩验证需另选已确认有压缩 extent
的文件，挂载选项本身不足以证明。若探测失败，记录首个错误、文件系统特性和
设备编号。此阶段不启动内核，也不证明 Linux 已完成 UFS 重新接管。

## EFI 实验与启动槽准备

### 标准 EFI 介质

`efi-media` 在原有串口入口新增 U-Boot Standard Boot 的 EFI 扫描。
启动时进入 USB ACM 控制台。UFS 和文件系统保留只读配置，EFI 变量保存在 RAM。

```bash
bash boot/loaders/u-boot/build.sh u-boot.tar.gz boot-donor.img dtbo.img out/umi-efi-media efi-media
```

在授权的临时启动中执行 `ufs init`、`scsi scan`，核对设备和已有分区。
以 `bootflow scan -l scsi` 列出候选，检查 ARM64 EFI 路径和实际分区；
用 `bootflow select <序号>`、`bootflow info` 核对后运行 `bootflow boot`。
此构建已通过主机编译及 DTBO 预检。真机物理 ESP、USB Host 与 VBUS、
GOP 到 Linux 帧缓冲及厂商安装器仍待验，详见[固件迁移计划](../../../docs/implementation-plan.md#固件迁移)。

### 触控与手机按键

图形菜单构建（`efi-touch`、`efi-recovery` 和独立 Recovery）在 Linux 主机上使用
`libcairo2`、`libfreetype6` 和 `fonts-dejavu-core` 2.37-8。共享的[资源生成器](../../../devices/xiaomi/umi/menu/assets.py)
校验两份字体摘要，预先生成字形和图标。设备上无需字体库，分发镜像时保留随附的字体许可。

`efi-recovery` 默认选中 `Boot fnOS`，五秒内无操作则启动。按键或触屏会取消自动启动。
`Umi Recovery` 进入[独立恢复环境](../../../docs/architecture/umi-recovery.md)。
`Standard EFI Boot` 提供下面三个入口和返回主菜单的 `Back`。

`efi-touch` 面向 CSOT 小米 10，启动即显示菜单。可单指点按，也可用音量加减移动、电源键确认。
`Boot USB EFI` 从已经插好的 USB-C OTG 安装介质启动首个可用的 EFI 项。
`Boot internal EFI` 扫描内部 UFS 的标准 EFI 路径。`U-Boot console` 退出至硬件串口，运行 `umi_menu` 可返回。

```bash
bash boot/loaders/u-boot/build.sh u-boot.tar.gz boot-donor.img dtbo.img out/umi-efi-touch efi-touch
```

菜单和日志在 ABL 的 1080×2340 帧缓冲上横屏绘制，手机 USB-C 口朝左。触控初始化失败时可继续用实体键。
此配置的 USB-C 用作 Host，诊断用的 USB ACM 仍由 `efi-media` 提供。
音量键和电源键也映射到 UEFI 控制台的方向键和回车。Linux 接管后由安装器内核负责输入。
实测范围见[能力表](../../../docs/xiaomi-umi/capabilities.md)。

### fnOS 启动槽

构建时指定第五个参数 `efi-lab`，启用 EFI 加载、Linux EFI Stub 所需的
initrd 协议及手动启动命令。默认仍为串口诊断，EFI 变量仅保存在内存中。

```bash
bash boot/loaders/u-boot/build.sh u-boot.tar.gz boot-donor.img dtbo.img out/umi-efi-lab efi-lab
python3 boot/loaders/u-boot/prepare-slot.py boot.img SHA256 ROOT_UUID NEW_SLOT_DIR
```

准备工具验证原生 Boot 镜像摘要、EFI Image、根 UUID 和 DTB 头，生成
`Image`、`initramfs`、`umi.dtb`、`boot.json` 和 `uboot.env`。
输出仅写主机上的新目录。默认 DTB 是原生 Boot 中的静态树，可通过
`--dtb` 指定其他树。运行时 DTBO 修订和内存保留区尚需验证。

在授权的 fnOS 管理会话中，将槽文件放到根卷的 `/.umi-boot/current/`。
确认内核对应的模块已存在。此步骤不包含更新器或自动回滚。真机执行
`ufs init`、`scsi scan` 后，按实际分区设置 `umi_dev`。根据本次
`bdinfo` 和运行时内存保留区选择互不重叠的 `umi_image_addr`、
`umi_initrd_addr`、`umi_dtb_addr`，并逐条输入准备工具输出的
`setenv` 命令。所有地址需覆盖相应文件大小，且避开固件和 U-Boot。
完成后可执行 `run umi_efi_current`。脚本先检查大小与 SHA-256，再调用
`bootefi`。只有已独立准备并核对 previous 的配置时才使用
`run umi_efi_previous`。

持久启动和恢复条件见[启动设计](../../../docs/architecture/umi-uboot-boot.md)。
`efi-lab` 尚无自动启动。固定配置验收镜像可用以下方式构建。

```bash
bash boot/loaders/u-boot/build.sh u-boot.tar.gz boot-donor.img dtbo.img \
  out/umi-efi-persistent efi-persistent NEW_SLOT_DIR/uboot.env
```

该镜像将单槽大小、摘要和启动参数固化在 Boot 中，使用板级分配的 RAM
地址。当前实验固定选择 `scsi 0:22`，对应验收机的 userdata。更换布局、
内核或根 UUID 需要重建该固定配置镜像。
真机结果见[验收记录](../../../docs/xiaomi-umi/evidence/uboot-efi-persistent-20261225.md)。

## efi-slots

实验配置扫描 SCSI 0 的前 128 个 GPT 表项，要求其中只有一个名为 userdata 的 Btrfs 分区。
在 Linux 上用已核对的槽目录和离线根卷 UUID 准备文件，输出目录的父目录需已存在。

```bash
bash boot/loaders/u-boot/build.sh u-boot.tar.gz boot-donor.img dtbo.img NEW_BUILD efi-slots
python3 boot/loaders/u-boot/publish-slot.py PREPARED_SLOT OFFLINE_ROOT/.umi-boot ROOT_UUID
```

发布器以目录锁串行化操作，在同一文件系统内暂存、同步并按内容摘要命名目录。
再次发布不同内容时，先将旧 current 清单同步到 `pending.bin`，再原子替换 current 和 previous，
最后同步目录并移除 pending。若在 current 替换后中断，重试会依据 pending 修复 previous 后再返回；
若在 current 替换前中断，重试会清除 pending 并继续发布。固件只读取 current 与 previous。
发布器不安装模块、不迁移旧布局、不删除历史版本。只用于可信离线目录。
每个清单为 184 字节，依次为 UMISLOT1、36 字节小写根 UUID、Image/initramfs/umi.dtb
各自的 4 字节大端长度和 32 字节 SHA-256，最后为前 152 字节的 SHA-256。
固件按这一摘要定位 kernels 下的目录。清单不接受命令、地址、路径或内核参数。
摘要只能检测损坏，不能认证发布者。

扫描成功后先验证 current。清单读取、根 UUID、长度或摘要校验失败时，自动尝试
previous 一次，重新读取清单并校验三个文件。双槽都失败、扫描失败或
`bootefi` 返回时进入 ACM 诊断。串口可用 `run umi_current` 或
`run umi_previous` 单独启动指定槽。固件不会改写磁盘清单，也不处理内核挂起或用户态失败。

两槽都要配好模块。若离线根卷已有[早期 RAM 探针](../../../docs/xiaomi-umi/evidence/uboot-efi-slots-20261225.md)
留下的带重启计时器的 previous，先用无计时器的可信槽重新准备。以飞牛官方内核为首选时，
在新的离线目录先发布参考槽，再发布 [c1193 构建](../../../docs/xiaomi-umi/build.md#c1193) 的 slot。

主机复测使用锁定源码的 sandbox_defconfig，在 cmd/ 下与构建脚本相同地编入
umi-slot.c，启用 FS_BTRFS、CMD_BTRFS、ZSTD、LIB_UUID、CMD_HASH、HASH_VERIFY、
CMD_ITEST、EFI_PARTITION。需要 sgdisk、mkfs.btrfs 和 dd。真实文件测试将
SANDBOX_RAM_SIZE_MB 设为 512。测试在新目录中操作副本，以 host 磁盘替代 SCSI，
记录 EFI 参数并模拟返回值，保留每个场景的日志。不会执行 ARM64 内核。

```bash
python3 boot/loaders/u-boot/test-efi-slots.py SANDBOX_BUILD NEW_TEST_DIR
python3 boot/loaders/u-boot/test-efi-slots.py SANDBOX_BUILD NEW_REAL_TEST_DIR \
  --slots NEW_OUTPUT/slot REFERENCE_SLOT
```

## efi-trial

实验固件继承 efi-slots 的文件验证，保留原有只读 UFS 策略。只适用于本项目
CSOT 参考 DTB。首次迁移需配套固件与稳定槽 DTB，普通内核更新只更新文件。

```bash
bash boot/loaders/u-boot/build.sh u-boot.tar.gz boot-donor.img dtbo.img NEW_BUILD efi-trial
python3 distributions/fnos/scripts/prepare-umi-trial.py LINUX_SOURCE NEW_PRIVATE_ROOT
```

后一个命令打包锁定的 BSP 源文件、设备适配、发布器、postinst 与三个 systemd 单元。
输出供本地使用，在目录中运行 `sha256sum -c usr/lib/umi/SHA256SUMS`。构建不连接设备或启用更新。
部署到设备时用 `tar --no-same-owner --no-same-permissions` 解包，或以 root 复制并确认
`/` 与受影响目录仍为 `0:0 0755`，不要把构建用户的属主带到设备根目录。
设备需要匹配的头文件、编译工具、kmod、dtc、cpio、zstd、Python 3.11+、官方 initrd 和 Umi 固件。
在已验证的 EFI 当前槽备份启动文件、模块和旧工具后部署。设备端 umi_ota_trial.py 的 enroll
先核对正在运行的稳定槽，再按当前内核 headers 构建、安装并加载 `umi-trial-memory.ko`，
为稳定槽准备预留请求页。全新试启动镜像在首启依次启用登记、暂存与确认服务。
手动部署后，确认 `umi-ota-enroll.service` 成功，且 `systemctl is-active umi-ota-stage.service`
返回 active。新的试启动镜像登记失败时，postinst 会停止内核配置并留下日志。
先在 RAM 启动新固件复核当前槽、请求页、看门狗与恢复路径，再考虑持久安装。

1. 内核 postinst 记录目标 release、已挂载的数据卷及 fstab 中配置为自动挂载的数据卷。umi-ota-stage 在系统重启的停止阶段检查
   dpkg、headers、模块、运行槽及根 UUID，确认当前稳定槽对应的内核包和模块树仍可用，
   再构建并验证 trial.bin 对应的候选文件。回退包或模块缺失时不发起试启动。
2. Linux 将一次性请求和清单末尾的 32 字节摘要写入 0xb03fe000 预留页。
   带 `umi.request=2` 的固件使用 UMITRY02。驱动在页首保留回读记录，从偏移 128 起
   每隔 128 字节另存一份，共 31 份，最后提交魔数。逐份回读后才报告入队成功。
   固件对 31 份记录逐位要求至少 20 票一致，仍须匹配完整候选清单摘要。新固件也识别旧请求。暂存带超时保护的新候选要求
   当前固件声明 `umi.request=2`，缺少该参数时保留队列，须先升级固件。诊断区不参与表决。
   Linux DTB 从原 4 MiB ramoops 区域拆分该页，保持原范围整体预留。U-Boot
   读取后立即清除并刷出缓存。请求缺失、校验失败或看门狗无法启动则按原策略启动。
3. 试启动前开启 30 秒硬件看门狗，Linux 早期加载 qcom-wdt，首次打开看门狗的期限为 300 秒。
   新候选在 initramfs 的 load_modules 后核对固件交接标记和槽摘要，启用内核延迟任务。
   240 秒内未进入提交阶段时请求正常重启，30 秒后仍未退出则紧急重启。此路径依赖内核仍能调度，
   不保证内核锁死、硬件失联或物理掉电恢复。稳定启动不启用该任务。
   EFI 返回则复位。umi-ota-confirm 核对 release、槽摘要、模块，最多约 140 秒内确认
   核心 fnOS 服务、当前 Nginx 监听端口上的 WebUI 及已记录数据卷的读写挂载状态。
   入队时已挂载的数据卷须能读取并匹配文件系统 UUID，ZFS 使用池和数据集 GUID 及绑定子路径。
   未挂载的 fstab 项若指定 UUID 也会核对。未指定 UUID 的未挂载项和旧版卷记录只检查挂载点、类型与读写状态。
   两次检查通过后用槽摘要一次性将健康检查期限切换为 30 秒提交期限。原超时任务已启动时拒绝提交。
   提交超时也会请求重启，30 秒后仍未退出则紧急重启。持久化槽位变更后，再用同一摘要解除内核超时任务，写入 `V` 并关闭看门狗，然后检查其状态。
4. 试启动失败后下次复位默认使用原 current。该流程只回退内核槽，不撤销软件包或数据迁移。
   同 release 重装、仍被上一槽使用的 release 和未解决的试启动均不可覆盖。
   若系统更新器跳过 postinst、直接复位或清理旧模块，自动更新或恢复仍可能失败。
5. 2026-12-26 真机结果：旧 `/dev/mem` 映射在 `no-map` 保留页上触发 `SIGBUS`，改由
   `umi-trial-memory.ko` 使用 `memremap()` 和持久化屏障读写后，c1275 候选经一次性暖重启请求启动，
   fnOS 健康检查通过并自动确认。随后在同一设备由 fnOS WebUI 安装 1.2.1202 和官方 c1275 包，
   首次暂存因 c1193 headers 被镜像组装删除而失败。恢复头文件并修复 built-in 模块识别后，
   真实关机暂存启动 c1275 并确认，current 为 c1275、previous 为 c1193。见[真实 OTA 记录](../../../docs/xiaomi-umi/evidence/fnos-ota-c1193-c1275-20261226.md)。
   无效 initramfs 和静态 PID 1 挂起候选均未能确认，后续启动回到原 current，previous 未变。postinst 的 abort-upgrade 残留请求已修复并经 run-parts 分发测试。
6. 后续验收见[全新系统自动 OTA](../../../docs/xiaomi-umi/evidence/uboot-webui-ota-autonomous-20261228.md)、
   [带卷 OTA](../../../docs/xiaomi-umi/evidence/uboot-ota-reliability-20261228.md)及
   [真机回退诊断](../../../docs/xiaomi-umi/evidence/uboot-trial-diagnostics-20261228.md)。

连上 USB 管理网络后，单独打开 <http://172.16.42.1:5668/umi-ota-status.html>
查看运行内核、候选版本和结果。状态页使用独立的只读服务，无需修改 fnOS WebUI 配置或文件。
状态页只接受 USB 管理端的 DHCP 保留地址 `172.16.42.2`，不提供登录认证。
可通过 `systemctl disable --now umi-ota-status.socket` 关闭。
命令行可用
`python3 /usr/lib/umi/distributions/fnos/scripts/umi_ota_trial.py status`。失败详情在
`journalctl -u umi-ota-stage -u umi-ota-confirm` 对应的单元日志及
`/var/log/umi-uboot-slot.log`。

支持启动诊断的 Boot 会在回退后传递 `umi.bootdiag`。配套 OTA 工具记录
`boot_diagnostic` 到命令行状态及确认服务日志。它区分请求缺失、预留页不可读、
槽清单被拒、载荷校验失败、看门狗未能启动，以及已经发起 EFI 交接或 EFI 返回。
交接标记只存放在原预留 RAM 页内，由下次启动一次性读取。断电或复位清除 RAM 时，
该标记可能丢失。看到“请求缺失”时只能判定本次启动未读到有效请求或交接标记。
“已经发起 EFI 交接”不能证明 Linux 已执行，也不能确定复位原因。
诊断不参与选槽，U-Boot 仍不写 UFS。可信的候选相关诊断须匹配该次回退槽的摘要。
旧 Boot 可与新 OTA 工具一起使用，但不会提供这些阶段信息。

支持槽位启动参数的固件会在内核命令行报告 `umi.bootargs=1`。将需要覆盖的参数写入
`/etc/umi-ota-bootargs` 后，后续候选会将参数写入自己的 DTB 并纳入槽位校验。
允许 `loglevel=0..8`、最多五位十进制的 `consoleblank` 和最多两位十进制的 `rootdelay`。
保留原有参数需保留文件，撤销参数可在下一轮生成槽位前清空文件。根卷、槽位标识和看门狗参数仍由固件控制。

## Zstd extent 主机测试

在 Linux 上用锁定的 U-Boot 源码构建 sandbox，启用 Btrfs、CRC32 和
host block 支持。测试需 root、`btrfs-progs` 和可挂载 loop 设备的内核。

```bash
sudo bash boot/loaders/u-boot/test-btrfs-zstd.sh /path/to/u-boot /path/to/u-boot.dtb NEW_OUTPUT_DIR
```

脚本创建独立的临时文件卷，确认 extent 使用 Zstd 后让 U-Boot 读取 4 MiB
文件，核对 CRC32。保留测试卷及日志以供复查。该测试属于主机 sandbox，
真机压缩读取结果另见[EFI 验收记录](../../../docs/xiaomi-umi/evidence/uboot-efi-persistent-20261225.md)。
