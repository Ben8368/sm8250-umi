# 小米 10 原生 fnOS 真机验收

`native` 可直接使用本地编译并锁定来源和摘要的内核包，也可使用 CI 产物。默认完整包含 `dtbo.img`、`boot.img`、`rootfs.img`、`rootfs.simg`、`lineage-dtbo.json` 和 `SHA256SUMS`。`boot.img`、`rootfs.img` 绑定同一个根 UUID。构建时从 LineageOS 官方 Umi 发布源解析当时最新的 DTBO、验证大小与官方 SHA-256，并用本次装配的 DTB 保护性检查全部 overlay；任一步失败都不出包。构建和 CI 不写真机。

## 开发刷写

用户要求刷写时，直接写入指定的项目镜像。无需刷前查询设备、核对历史记录、读回 DTBO、检查分区容量或重复校验摘要。写入 `userdata` 会覆盖原系统与数据。仅刷 Boot 时执行 `fastboot flash boot boot.img`，成功后执行 `fastboot reboot`。

## 写入并启动（不做 RAM 探针）

用户要求全量刷入时，直接写入项目完整镜像并重启。RAM 探针不能代替刷写。

全量刷写依次执行 `dtbo → boot → userdata → reboot`。每一步成功后继续。使用项目随包镜像。禁止刷入 LineageOS 的 `boot.img`、`recovery.img` 或 `vbmeta.img`。

构建会将通过验证的 `rootfs.img` 转为 `rootfs.simg` 并记录两者摘要。刷写使用随包的 `rootfs.simg`。旧包缺少 sparse 镜像时，可在 Linux 上安装 `android-sdk-libsparse-utils` 后转换：

```bash
bash distributions/fnos/scripts/make-sparse-image.sh rootfs.img
```

sparse 镜像使用 Android sparse v1.0，镜像范围内的所有数据块（包括全零块）均以 RAW chunk 显式写入，单个 chunk 不超过 64 MiB。这样展开后的字节与 raw 镜像一致，不会因 `DONT_CARE` 跳过镜像内部区段。Fastboot 只写 sparse 头声明的镜像长度，不会清除目标分区剩余尾部或其他 GPT 分区。当前 Umi 验收镜像约 10.9 GB，`userdata` 为 64 GiB，另有独立用户存储分区；因此该命令不等同于整块用户区清除。需要无旧数据的全新验收时，须在维护流程中另行清除已确认的用户数据范围，并将结果单独记录。fastboot 会按 `max-download-size` 自行分片，刷写时不要再传 `-S`：

```bash
fastboot flash dtbo dtbo.img &&
  fastboot flash boot boot.img &&
  fastboot flash userdata rootfs.simg &&
  fastboot reboot
```

用 `tee` 记录 fastboot 日志时加 `set -o pipefail`，否则 `tee` 的退出码会掩盖 fastboot 的失败。

PowerShell 可逐步执行相同命令。写入失败时停止后续写入。按需保留 Fastboot 输出作为验收记录。

### 本机全清验收补充

2026-12-27 的 Xiaomi Umi CSOT 实测，在已确认的分区布局上执行 `fastboot erase primary` 清除独立 sda35，再执行 `fastboot erase userdata` 清除 64 GiB 系统分区尾部数据，随后按上述顺序刷入 `dtbo`、`boot`、`userdata` 并重启，所有命令退出码为 0。`primary` 是本机当前 GPT 对应 sda35 的分区名，只适用于已确认相同布局的设备，不应作为其他机型的通用分区名。完整证据见[全清 c1193 重刷记录](xiaomi-umi/evidence/uboot-clean-c1193-reflash-20261227.md)。

本机同布局的重复清理命令为：

```bash
fastboot erase primary &&
  fastboot erase userdata
```

随后再运行上方标准 `dtbo → boot → userdata → reboot` 刷写顺序。全清步骤仅针对这台 Umi 已验证的分区布局。

## Windows 驱动故障恢复

新主机出现 `< waiting for any device >` 时，检查 Windows 的 USB 驱动绑定。
本次曾出现设备管理器显示 Android、错误码 28 的情况，硬件 ID 为
`USB\VID_18D1&PID_D00D`。仅在识别失败时使用下面的主机诊断命令。

```powershell
Get-PnpDevice -PresentOnly | Where-Object {
    $_.InstanceId -like 'USB\*' -and $_.Status -ne 'OK'
} | Select-Object Status, Class, FriendlyName, InstanceId
```

按实际硬件 ID 在 [Microsoft Update Catalog](https://www.catalog.update.microsoft.com/Search.aspx?q=USB%5CVID_18D1%26PID_D00D) 查找
Windows 对应架构的签名驱动。本次使用 Google Android Bootloader Interface
11.0.0.0（更新 ID `76f2c233-6100-4a64-8bee-113c2da0991d`）。
下载 CAB 后解压，确认 INF 包含实际硬件 ID，且目录签名有效。Google USB Driver
单独下载的版本可能不包含此 ID，须查看 INF。不要修改签名 INF 或关闭签名验证。

在管理员 PowerShell 中执行以下命令，路径替换为 CAB 解压目录。

```powershell
Get-AuthenticodeSignature .\androidwinusb.cat
pnputil /add-driver .\android_winusb.inf /install
```

安装可能触发 Windows 管理员授权。驱动绑定后继续已授权的刷写流程。
若 fastboot 自身打印 `fetch:super ... unknown command`，以各分区的
`Writing ... OKAY` 和命令退出码判断写入结果。保留重启命令的结果。

## USB Host 与设备模式往返

原生 CSOT 发布配置通过 PM8150B Type-C 协商自动切换数据角色。先通过 Wi-Fi 建立独立管理会话，再用同一次开机验收以下三个阶段。运行命令前把 `check-umi-usb.py` 从原生镜像包或仓库的 `scripts/` 目录复制到 Umi 的管理会话工作目录。

1. 把 Umi 接到电脑上。确认电脑能访问 `http://172.16.42.1:5666` 并收到完整的 `UMI_BOOTLOG/1` 帧。保存第一次采样。
2. 拔开电脑，插上标准 OTG 转接头和一块可用于验收的外接盘。用 `lsblk -S -o NAME,TRAN,MODEL` 确认选中的整盘，把 `/dev/disk/by-id/` 下对应的整盘路径赋给 `USB_DISK`，再读 1 MiB。保存实际驱动和 Type-C 供电角色。
3. 完成磁盘操作并卸载外接盘，拔掉 OTG，重新接上电脑。确认 NCM 可以访问 WebUI，ACM 再次收到完整启动摘要，并核对三个报告的 boot ID 一致。

```bash
set -o pipefail
python3 check-umi-usb.py device | tee usb-before.json
sudo python3 check-umi-usb.py host "$USB_DISK" | tee usb-host.json
python3 check-umi-usb.py device | tee usb-after.json
```

USB 设备控制器在切回设备模式时重新触发 NCM 和 ACM 服务。保留 USB 角色、外接盘驱动、读取结果和电脑端 WebUI/ACM 记录。另行记录供电 hub、Host 与充电并行、U 盘写入和 fnOS 建卷的验收结果。

## 验收 fnOS

- **内核日志。** 冻结音频的发布 DTB 不应再探测 `/audio-codec` 或两颗 CS35L41，journal 中不应出现 `supply VA not found`、`Subsystem ID not found` 或 `mbhc-buttons-vthreshold-microvolt`。PCIe 使用内置的电源控制器枚举 QCA6390；首次链路等待可能打印 `Device not found`，须继续确认端点枚举、ath11k 加载及实际连接。检查 `qcom-battery` 和 `umi-wired-pps` 的注册及充电状态。`ufshcd-qcom ... vdd-hba-supply` 仍是信息级提示，不据此判定 UFS 失败。
- **首启与 USB。** 电脑应同时发现 NCM 网卡和 ACM 串口。串口不用输入即可捕获完整 `UMI_BOOTLOG/1` 摘要，不应有 getty 或 shell。调试镜像在采集器连接时还应回放本次 journal 并跟随新记录，重连应能重新读到启动记录。记录内核、根文件系统、DTBO 活动索引及 USB 地址。摘要中的 `dtbo_sha256=unavailable` 表示运行时未取得读回摘要；单独保留已验证的随包摘要和 Fastboot 写入证据，不冒充读回，也不把该值当成串口失效。USB DHCP 应分配 `172.16.42.2/24`，不下发默认网关或 DNS。在 <http://172.16.42.1:5666> 创建管理员账号并登录。仅 DHCP 失败时，在已识别的 USB 网卡上临时手配地址并单独记录。
- **日志与存储。** 如果容量异常或出现报错，先不要重启、初始化、扩容或改分区。网页登录后的事件日志和 USB 摘要都不能代替内核与系统 journal。通过本地 USB 网络上的 SSH 登录管理员会话，用 `sudo bash collect-boot-evidence.sh 0` 将**完整内核 journal、系统 journal、dmesg、warning 以上日志、失败服务和只读 GPT**收集到电脑。`-1` 或 Boot ID 可选择保留的历史启动；块设备、dmesg 和服务状态始终是采集当时的现场。保留 boot ID、设备时间和单调启动时间；看到 `[collection failed: …]` 要核对具体缺失段。若系统没有启动到 journald/SSH，使用恢复路径检查已有的 pstore/持久 journal，不把缺失日志当成没有错误。对照块设备与分区容量、SCSI LUN、根挂载、Btrfs 实际容量和向导候选；匹配型号不能证明小容量设备可安全用作数据盘。只在获准使用、已核对节点的独立测试盘上做读写。原始日志留在本地，外发前审查并脱敏。
- **重启与恢复。** 从已安装的 fnOS 请求进入 Fastboot，确认目标设备成功枚举，再重启回同一套 fnOS 并复查登录和存储。保留启动日志、镜像与内核包摘要、源提交和 Linux 提交；只有使用 CI 时才记录 Run ID 与 Attempt。分别记录内核、fnOS 用户态和 OTA 的实际验收结果。

系统盘容量划分参见 [Umi 存储布局](umi-storage-layout.md)。在已切分的 64 GiB 布局上，原生镜像首次启动时自动将根 Btrfs 扩至现有分区边界。

### UFS、内存回收与 CPU 调度

使用同一份默认 `csot` 构建逐项验收。每项记录实际负载、持续时间、执行结果和对应 kernel journal 时间段，按 [证据模板](templates/evidence-record.md) 绑定设备、Boot ID、源码及产物摘要。

- **Auto Hibern8**。读取 Qualcomm UFS 控制器的 `auto_hibern8`，记录计时器微秒值或返回的错误。计时器反映 AH8 配置，时钟请求和节能收益需要对应的硬件证据。重复空闲后读取获准使用的测试文件，再重启确认 UFS LUN 与 Btrfs 根卷可用。记录是否出现 UFS 超时、链路重置或块设备 I/O 错误。
- **MGLRU**。确认 `/sys/kernel/mm/lru_gen/enabled` 的最低位为 1，记录 `/proc/swaps` 和 `/proc/pressure/memory`。使用可结束的容器负载产生内存压力，记录 zram 使用量、回收压力、OOM 事件和 NAS 服务响应。
- **调度**。在相同 CPU 频率策略、温控和服务负载下运行 NAS 并发任务，记录吞吐和交互延迟。采集 `/proc/pressure/cpu`，需要排查迁核时记录 `sched_migrate_task` 和唤醒到运行的延迟。用前一已验收构建的同负载记录对照性能。

### 影视硬件转码与相册推理

原生 fnOS 的影视服务会创建 OpenCL 图像。在已安装的 Umi 上运行 [check-media-opencl.sh](../tools/verify/check-media-opencl.sh)。脚本使用 `mediasrv` 正在使用的挂载命名空间和加速环境，验证 NV12 经 OpenCL 上传和下载后由 Qualcomm Venus 编码，再以带音轨的 HLS 输出验证封装。两种输出都须能解码回 16 帧。然后在飞牛影视中选定低于源分辨率的画质，确认实际影片持续播放，并查看 `/usr/trim/logs/mediasrv.log` 和同一时间的内核日志。

2026-12-02 的 fnOS 1.2.1202 真机上，OpenCL 加载器最初没有可用平台，影视报告 `av_hwdevice_ctx_create` 失败。Debian Bookworm 的 PoCL 3.1 能创建设备，三平面的 `yuv420p` 测试也能编码。实际播放在 NV12 色度平面分配处报 `Failed to create image for plane 1: -59`。影视服务单独加载 PoCL 4.0 后，OpenCL 由 CPU 执行，NV12 经 Venus 硬编的裸流通过 16 帧回读。合成样片和原影片的严格 HLS 测试均在前两个包的 DTS 都为 0 时中止。原影片包跟踪确认第一个 35 字节的包只有 SPS/PPS，第二个包才是 IDR 首帧。允许 FFmpeg 命令行调整 DTS 后，原影片的短样本 HLS 可解码出 60 帧。

网页端 480p 试播在播放约 6 秒后停止推进。原 HLS 的分片均由飞牛自带 FFmpeg 成功解码，检查同期缓存和 `trim_nginx` 访问记录则确认浏览器连续重取相邻两个 2 秒分片；网关的成功响应并未解决客户端边界停顿。对同一飞牛影视输出请求（848 × 848、NV12）将 H.264 编码回退到 ultrafast / zerolatency `libx264` 后，同一页面依次播放完两条短片并自动切到下一条，未再停在原来的分片边界。此窄回退保留其他输出尺寸的 Venus 编码。

运行时兼容库仅在与飞牛自带 `libavcodec.so.62` 版本完全匹配时启用：合并 Venus 独立 SPS/PPS 包；对 High 10 H.264 输入回退到 FFmpeg native decoder（实测该输入由 Venus 收到 338 包而输出 0 帧，native decoder 成功）；仅对实际观察到的 848 × 848 NV12 H.264 影视输出回退到 ultrafast / zerolatency `libx264`。HLS 音视频分片的独立回读和网页短片播放已通过；跳转附近存在短暂缓冲，更长影片、片尾和进度拖动仍需验收。OpenCL 本身由 PoCL CPU 执行，不将 H.264 10-bit 软件解码与 Adreno 3D 加速混为一谈。实验跟踪钩子未纳入交付源代码。

在相册发起人脸识别和智能识别后，分别查看 `ai_manager` 下 `com.trim.face_det/stdout.log` 和 `com.trim.txt2vec/stdout.log`。记录实际设备和执行后端。真机当前运行 CPU，日志包含 `CPUExecutionProvider`。内核包包含 `qcom_q6v5_pas` 和 `fastrpc` 模块，当前镜像缺少设备树指定的 CDSP 固件，现场也没有 FastRPC 设备节点。[postmarketOS 的 Elish 固件配方](https://gitlab.com/postmarketOS/pmaports/-/raw/master/device/testing/firmware-xiaomi-elish/APKBUILD)提供了含 `cdsp.mbn` 的候选归档，已按配方的 SHA-512 核验。该固件为专有二进制，仍需验证它在 Umi 上的 CDSP 启动、FastRPC，以及飞牛 QNN 运行时能否执行模型推理。

### 蓝牙控制器与出厂地址

`hci0` 和 `QCA setup on UART is completed` 只能确认传输和固件加载。用 `sudo btmgmt --index 0 config` 检查控制器状态。若仅缺 `public-address`，先从该台设备的原厂系统或可信备份核对其公用蓝牙地址。蓝牙与 Wi-Fi 的地址需分别核对。

原生 CSOT 镜像的设备树提供固定蓝牙地址，刷入后可直接使用。多台设备使用同一地址时，配对身份会冲突。需要独立身份时，可按设备核实地址并在私有 DTB 中设置 `local-bd-address`，已有[私有地址配对记录](xiaomi-umi/evidence/radio-pairing-20261221.md)。此类私有产物不得提交仓库。

镜像通过 dpkg 安装固定摘要的 Debian Bookworm ARM64 BlueZ 包。对于控制器仅缺公用地址的环境，镜像提供 `umi-bluetooth-address@.service`。将核实的公用地址写成单行 ASCII 文本后执行下列命令。输入文件应放在私有目录中。导入会以 `0600` 创建 `/etc/umi-bluetooth-address`，已有不同地址时会保留原文件并报错。后续启动由内部 QCA6390 的 udev 事件触发服务。控制器已报告不同地址时服务会拒绝覆盖。通用镜像组装和成品校验都会检查地址文件是否存在。自动读取出厂地址的来源待真机验证。

```bash
sudo /usr/local/libexec/umi-bluetooth-address --import-address /root/verified-umi-bt-address.txt
sudo systemctl start umi-bluetooth-address@hci0.service
```

示例中的 `hci0` 应替换为本机内部控制器的索引。可从原厂 Android 的设备信息或同一台设备的可信备份取得地址。如果备份格式为二进制，先用相应来源确认解码方式，再提供文本。

分别检查 `btmgmt info` 回读地址和 `bluetoothctl show` 的控制器状态，再实际扫描、配对、连接测试设备并重启复测。2026-12-01 的真机 `6.18.66-csot90-sm8250` 已确认 BlueZ 运行且控制器仅缺公用地址。2026-12-02 的 OTA 重启日志显示 `ConditionPathExists=/etc/umi-bluetooth-address` 未满足。该设备的出厂地址和实际配对仍待确认。

### 原生 fnOS OTA 后检查

2026-12-02 的测试机由 fnOS 1.1.31 升到 1.2.1202。官方内核包 `6.18.18.c1276-trim` 安装完成后，实际启动版本仍是 `6.18.66-csot90-sm8250`。后续验收需同时核对 dpkg、`uname -r`、启动分区回读和运行内核的模块清单。

厂商升级会重建扩容服务并恢复部分模块请求。原生 Umi 的 `resize-rootfs.service.d/90-umi-layout.conf` 在存在 Umi 布局标记时跳过厂商扩容单元。已有安装机可运行 `sudo /usr/local/libexec/umi-reconcile-module-loads` 查看镜像策略涉及的文件是否发生变化，再用 `sudo /usr/local/libexec/umi-reconcile-module-loads --apply` 修复已知的模块请求。遇到整份列表与原策略不符时先检查差异。

Docker 在升级前一次启动成功，随后管理器记录 `No data root, stop docker service`。升级后 Web 界面也显示存储路径未设置。在 Docker 概览选用现有的「存储空间 1」后，2026-12-02 11:37:36 串口记录 `Started docker.service`，Web 网络页列出 `none`、`host`、`bridge`。如配置卷后仍失败，用 `sudo bash collect-boot-evidence.sh 0` 收集 `ExecStartPre`、退出状态和对应 journal。

### 原生 ARM64 网页下载权限

在网页上传独立测试文件，记录本机 SHA-256；用同一普通账号先通过 SSH 读回，再用网页下载并在电脑上单独校验。重启后再核对文件、存储卷 UUID 和下载字节。网页列表能看到文件、SSH 能读取文件，都不等同于网页下载成功。

2026-12-01 的真机短时跟踪确认，厂商 ARM64 `multiple-downloads` 用旧 `faccessat` 传入 fnOS 权限查询选择器 `-0x5452` 和 `MAY_READ`，原内核在文件描述符解析阶段返回 `EBADF`。发布档位单独接入这个选择器，转发给 `faccessat2` 使用的同一 ACL 检查器，保留调用者权限、路径及组参数校验；不拦截其他 fd，不移植其他私有操作，也无需修改卷 ACL。在隔离的 ARM64 虚拟机上挂载测试用 Btrfs (`-o trimacl`)，以 root 运行 `scripts/tests/probe_umi_legacy_trim_access.py /run/volume`，验证允许、拒绝、非法参数、非特权用户不能代查与普通访问。该测试不能代替设备网页下载。


历史测试机的临时 `/run` 媒体配置不随新镜像安装。当前原生镜像的独立
FFmpeg 工具及 ABI 限制见 [RootFS 文件层](rootfs-overlays.md)，不等同于本节的媒体服务修复。
