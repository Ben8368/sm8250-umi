# c1275 启动日志全量分诊

日期为 2026-12-27。对象为 Xiaomi Mi 10 Umi CSOT，当前运行 fnOS 1.2.1202 与 `6.18.18.c1275-trim`。日志覆盖本次启动到 13:02 的完整 systemd journal，并包括调试期间执行的服务重启。

## 原始日志与当前健康状态

设备端完整文本日志位于 `/var/log/umi-c1275-boot-journal-20261227-post-triage.log`，权限为 `0600 root:root`。文件有 8,610 行、1,389,672 字节，SHA-256 为 `8c281642954b03227491e72d1844a7c354a53de91ae5951b266478c4a826a8f2`。通过 `journalctl -b -o json` 统计到 1,099 条 priority 3 或 4 记录，其中 priority 3 为 512 条，priority 4 为 587 条。文本行数包含多行内核调用栈。

13:02 复查时 `systemctl --failed` 无失败单元，`dpkg --audit` 返回 0，Wi-Fi 已连接，`/vol1` 为 Btrfs，WebUI `/login` 返回 HTTP 200。NUT、Avahi 与 USB DHCP 服务状态均正常。

## 分诊和处置

| 类别 | 日志证据与判断 | 处理状态 |
| --- | --- | --- |
| ifupdown 缺少 interfaces 配置 | 旧服务尝试调用 `ifup` 和 `ifquery` 时找不到 `/etc/network/interfaces`。网络实际由 NetworkManager 管理。 | 已在镜像源码提供 loopback-only 配置，并已在设备运行配置中应用。重启 networking 服务成功。 |
| USB `.link` 名称警告 | 原规则按动态接口名匹配，udev 报接口命名不确定。 | 已改为匹配实测 USB 控制器路径。源码和设备配置一致，`udevadm test-builtin net_setup_link` 应用规则时不再出现该警告。 |
| 无 UPS 配置时启动 NUT 探测 | 系统没有 UPS section，原 driver enumerator 会报找不到可用驱动。 | 源码和设备 drop-in 增加配置条件。设备单元结果为 `exec-condition`，表示按预期跳过。 |
| Avahi 启动过早 | 它先于 NetworkManager 启动，出现 chroot 和 resolver 文件错误。NetworkManager 就绪后，Avahi 重启无此类错误。 | 源码和设备 drop-in 增加对 NetworkManager 的依赖顺序。设备侧重启后服务正常，journal 没有新增 Avahi priority 3 或 4 记录。 |
| USB DHCP 与 OVS 接口建立竞态 | 初始日志在 OVS 端口出现前报告接口不存在。设备侧按 OVS 服务顺序重启后，仅剩一条 `umiusb0` 不存在的提示，因为当前使用 OVS 内部接口，服务仍同时监听切换前后的两个接口名。 | 源码和设备 drop-in 让 DHCP 服务等待 `ovs-vswitchd`。服务运行正常，Wi-Fi、存储和 WebUI 未受影响。残留提示对应当前未使用的备用接口名，不代表 DHCP 服务失败。 |
| OVS DNS resolver 启动提示 | OVSDB 与 ovs-vswitchd 各报告一次启动时 `/etc/resolv.conf` 尚不可读。随后 NetworkManager 建立解析配置，当前 OVS 正常运行。 | 记录为启动期间解析配置竞态，尚未在新镜像中复验是否消除。未通过压制日志处理。 |
| UFS 分区文件系统探测 | 约 492 条内核 priority 3 记录来自多个 UFS LUN 分区上的 exFAT、F2FS、EROFS 和 ISO9660 探测失败。它们属于探测噪声，当前 `/vol1` 已挂载且容量可见，没有卷损坏证据。 | 未屏蔽内核消息，也未改变块设备策略。仍需确认哪些分区由 fnOS 自动探测以及如何避免重复探测。 |
| PCIe regulator 与重试 | PCIe 控制器报告 `vdda` 与 `vddpe-3v3` 未提供而退回 dummy regulator，主机初始化重试 8 次。随后 Gen 2 x1 链路起来，QCA6390 被枚举，Wi-Fi 可用。 | 未填写未经板级证据确认的电压映射。PCIe 早期重试与供电绑定仍是内核待查项。 |
| DSI 时钟配置警告 | CSOT 面板 probe 期间 `clk-rcg2` 的 `update_config` 有 3 组调用栈。桌面和面板当前可用。 | 保留为真实内核 WARN，未通过降低级别或隐藏日志处理。需要匹配的 6.18 源码、时钟配置和真机复验。 |
| 其他内核与驱动记录 | 有一次 DPU frame event overflow，以及 Type-C `tx_sig`、Bluetooth IBS 确认超时、UFS 时钟和可选 regulator 提示。相关设备当前可运行，现有日志不足以确认硬件后果。 | 保留原始记录，暂不猜测修复参数。后续按对应子系统做针对性验证。 |
| 电池遥测刷屏 | 充电策略每秒输出一次 INFO，完整启动期间共 2,326 条周期遥测记录。 | 源码已将周期遥测改为 `dev_dbg`，静态回归测试通过。正在运行的 c1275 模块没有被替换，因此设备当前日志行为尚未改变。需要随下一份内核构建部署后复验。 |
| UFS 设备扫描打开失败 | 有一条 `/dev/sde: Can't open blockdev`，出现在 Linux 通用文件系统探测路径。现有记录没有将 `/dev/sde` 映射到物理 LUN 或 fnOS 数据卷，也没有对应服务失败。 | 暂不禁用扫描或屏蔽错误。将结合 udev、块设备拓扑和触发服务继续追踪，确认属于临时设备竞态还是无效节点。 |
| ISO9660 与 FAT 探测提示 | ISO9660 探测遇到不支持的扇区大小共 82 条；FAT 字符集提示 413 条。它们发生在自动探测其它分区时，和当前已挂载的 Btrfs 数据卷是不同路径。 | 未改分区或文件系统配置。保留原日志，待与具体设备节点和挂载请求关联后决定是否减少无效探测。 |
| journald 上次非正常关机恢复 | 本次启动时 journald 报告旧 `system.journal` 未干净关闭并改名恢复。运行期间第一次执行 `journalctl --verify` 命中正在写入的活动文件；执行 `journalctl --sync` 后重新校验所有文件通过。 | 当前 journal 校验通过。该记录说明此前有过非正常关机或掉电路径，尚无证据归因于本次内核 OTA；后续需核对关机、看门狗与供电事件。 |
| UPS 低电量事件与遥测冲突 | 原始启动日志之后，trim_sac 在 13:19 记录 `UPS_ONBATT_LOW_BATT`。同一时段 sysfs 与 UPower 显示电池约 88%、USB 输入在线、非电池供电且无低电量告警，NUT 服务按无 UPS 配置跳过。 | 暂记为 fnOS 用户态事件与内核电源遥测不一致。未修改充电阈值或 UPS 策略，需继续追踪 trim_sac 事件来源与字段映射。 |
| NFS pNFS helper | `nfs-blkmap` 找不到 NFS blocklayout pipe。当前没有 pNFS mount 证据，单元没有失败。 | 视为可选 pNFS 路径的提示，保留 NFS 功能，不做全局禁用。 |
| RPC 客户端启动竞态 | 多个 fnOS RPC 客户端早期报告 broker socket 尚未出现，之后恢复，当前无失败单元。 | 记录为瞬时启动竞态。尚未添加新的等待脚本，避免未知厂商 RPC 依赖形成启动死锁。 |
| 服务日志级别与诊断探测 | `trim_file_monitor` 和 `share_service` 有 priority 3 的进度文本。另有一条 SSH connection reset 来自本次调试时的端口探测。 | 前两类服务均正常运行，reset 为本次诊断动作产生。没有将其记为系统故障。 |

## 13:47 复查补记

截至 13:47，当前启动 journal 共 1,106 条 priority 1、3、4 记录，其中 priority 4 为 587，priority 3 为 515，priority 1 为 4。priority 1 的四条是此前诊断命令的 `sudo` 认证失败，priority 3 中三条 SSH key-exchange 关闭也来自诊断探测；已从系统故障归类中剔除。此轮检查确认 `NetworkManager`、Avahi、USB 网络服务和 `trim_sac` 均 active，`systemctl --failed` 为空，`dpkg --audit` 无输出，`journalctl --verify --quiet` 返回 0。

Wi-Fi `TP-LINK_5002` 已连接并取得 `192.168.68.178/24`。`/vol1` 由 mapper 上的 Btrfs 以读写方式挂载，容量 163 GiB、剩余约 161 GiB。WebUI 在 `http://127.0.0.1:5666/login` 返回 200；80 端口将 `/login` 重定向到 5666 端口，属于入口转发。另一次扫描中 `/dev/sde` 对应 UFS host `1d84000.ufshc` 的 LUN 4，`/dev/sdf` 对应 LUN 5。此前的 `Can't open blockdev` 是单条历史消息；当前数据卷健康，扫描器/服务的具体调用者尚未确认，不能据此认定 UFS 或数据卷损坏。

本次优先级统计把调用栈的逐行记录也计入 journal 条数，所以 1,106 不等于 1,106 个独立故障。仍需针对 UFS 自动文件系统探测、PCIe 供电描述与链路重试、`clk-rcg2` DSI 像素时钟更新失败、DPU event overflow、Type-C `tx_sig`、Bluetooth IBS 超时、UFS ref-clock 提示、OVS DNS 初始化顺序、RPC broker 早期竞态及 trim_sac UPS 事件分别拿到触发方证据。没有对这些项降低日志级别，也没有加入推测性的电压或时序参数。

## 变更与验证边界

本轮新增的 Avahi 与 USB DHCP systemd 顺序修复已写入 Umi overlay，也已应用于当前设备。设备上执行了 `systemd-analyze verify umi-usb-network.service avahi-daemon.service`，退出码为 0。相关 ifupdown、NUT、USB `.link` 和充电日志静态测试通过。Python 3.11 下内核归档安全解包此前被 `tarfile.extractall(filter="data")` API 可用性阻断，现以只解出预先校验的普通文件和目录修复，并新增路径穿越回归测试。Linux builder 上以 root 执行 fnOS 脚本测试，161 项通过。活动 journal 同步后 `journalctl --verify --quiet` 返回 0，完整日志文件 SHA-256 为 `8c281642954b03227491e72d1844a7c354a53de91ae5951b266478c4a826a8f2`。

仓库工作区仍有用户此前保留的未提交变更，本记录没有提交或清理。已确认的 ifupdown、NUT、USB `.link`、Avahi、USB DHCP 启动顺序、充电策略日志量、Python 3.11 安全解包和 sparse 零块处理分别有源码或配置修复及相应主机/设备测试；这些变更是否全部存在于本次运行镜像，须以镜像清单和实机文件模式核对。c1275 PCIe regulator、DSI 时钟、DPU overflow、Type-C、Bluetooth IBS 和 UFS 时钟问题尚无根因修复；UFS 分区探测、OVS resolver 启动竞态、RPC broker 早期未就绪以及 trim_sac UPS 事件也仍需进一步追踪。上述项不会因当前服务健康检查通过而视作已解决。此日志记录不能表述为所有内核告警已消除，也不能替代后续干净刷机与真实 OTA 验收。


## 15:25 重启后复查

按授权于 15:20:31 CST 重启设备。新启动时间为 15:21:06 CST，运行 `6.18.18.c1275-trim`。内核命令行带有 `umi.policy=trial1` 和 slot 标识 `4e8d6145b5136e521a01f9aada0d7671274dd763aa566ce74dc2a247c004eebb`。本次启动没有 journald 报告旧 `system.journal` 非干净关闭或改名恢复。前次 shutdown 时 timesyncd 在 journald 之前停止，随后 journald 停止。新启动首条内核时间晚于上次 journald 停止约 31 秒，符合保存时钟预留 30 秒的设计。本结论仅覆盖这一轮重启。

设备端本次完整 journal 文本位于 `/var/log/umi-c1275-post-final-review-20261227.log`，权限为 `0600 root:root`。快照有 4,495 行、539,220 字节，SHA-256 为 `d53621e1269e4a31f6642d11714ce37d6c082dbdfa1528a9c78ad3d4d7adee3b`。对应 JSON journal 有 4,496 条记录，priority 3 为 513 条，priority 4 为 583 条，priority 5 为 134 条，priority 6 为 3,228 条，priority 7 为 23 条，另有 15 条未标 priority。优先级记录数包含逐行内核调用栈，不能按同等数量理解成独立故障。

启动后 `systemctl --failed` 为空，`dpkg --audit` 无输出，`journalctl --verify --quiet` 返回 0。Wi-Fi 已连接到 `TP-LINK_5002`，接口由 `ath11k_pci` 驱动。PCIe 总线上已枚举 `0000:01:00.0`。`/vol1` 是读写挂载的 Btrfs，WebUI `/login` 返回 HTTP 200。电池复查值为 88%，设备存在，USB 电源在线但未充电。

本轮确认的处置结果如下。

| 项目 | 本次结果 |
| --- | --- |
| USB DHCP 与 OVS 时序 | DHCP 等待 OVS 接口连通后再绑定。启动时 dispatcher 按接口 up 事件重启服务，最终绑定 `umiusb0-ovs`。本次 dnsmasq 的 `interface umiusb0 does not currently exist` 告警为 0。 |
| 时钟与 journald | 一次真机重启后没有旧 journal 非干净关闭提示，journal 验证返回 0。 |
| Wi-Fi、存储和 WebUI | Wi-Fi 已连接，`/vol1` 读写挂载，WebUI 返回 200。 |
| 主机回归 | Linux builder 执行 fnOS 脚本完整测试，176 项通过。`git diff --check` 无输出。 |

设备上 USB helper、时钟保存 helper 和保存单元分别与工作区对应文件哈希一致，SHA-256 依次为 `7c3b8c54582526c286430f2dbcbb1694aada8159a0857c2fe7ea47b921b067d6`、`8ae14b664c95b8ed361e7b2127fd3c74b6a7068b389da1c5fd59de7ec748998d` 和 `077e4c53193cd2fae0407b6498d27e744291ac2f92df4256c40b319d8d03865c`。

仍有未修复但已分类的日志项。

| 类别 | 本次日志与影响 |
| --- | --- |
| PCIe host init | `cannot initialize host` 10 次，`vdda` 与 `vddpe-3v3` dummy regulator 提示各 11 次。donor 设备树没有 PCIe host 的这两个供电映射，随后 PCIe 设备仍被枚举，Wi-Fi 可连接。没有猜测电压，也没有把 PHY 电源套给 host。需先确认板级供电连线和驱动 regulator 语义。 |
| DSI 时钟 | `clk-rcg2 update_config` WARN 三次，面板可显示。保留真实告警，不能靠降低日志级别认作修复。 |
| DPU frame event | 本次启动没有复现上一轮的 frame event overflow。上一轮记录仍保留，不能据此宣布驱动问题永久消失。 |
| Type-C、Bluetooth、UFS 时钟 | 本次各有两条 Type-C `tx_sig`、一条 Bluetooth IBS wake ACK 状态记录和一条 UFS ref-clock 默认值回退。Wi-Fi、USB 和 Btrfs 卷可用，尚无足够证据安全调整硬件时序。 |
| UFS 文件系统探测 | 多个块分区被 exFAT、F2FS、EROFS、ISO9660 尝试并报告格式不匹配。实际 `/vol1` Btrfs 正常挂载，没有卷损坏证据。没有屏蔽探测日志或更改分区策略。 |
| pNFS blocklayout | `nfs-blkmap` 报缺少 `/run/rpc_pipefs/nfs/blocklayout`，当前没有 pNFS blocklayout 挂载。一次 mount ordering drop-in 试验未解决缺少的 endpoint，已撤回，没有留下无效配置。 |
| Trim 应用启动探测 | `can not probe trim dev` 五次、一次 broker connecting error 和一次文件监控 stale watch 删除提示，随后相关服务保持 active，系统没有 failed unit。属于 fnOS 专有应用初始化路径，尚未找到可安全修改的配置或源码。 |
| UPS 兼容事件 | `trim_sac` 发出一次 `UPS_ONBATT_LOWBATT`。之后复查的电池 sysfs 显示 88% 且电池存在，USB 电源在线但未充电。应用包含可配置的电池策略阈值，未读取到当前阈值前不能判断事件是否误报，暂不屏蔽。 |
| Samba workgroup 发现 | 本次启动没有复现上一轮 `WORKGROUP current master browser = UNKNOWN`。`nmbd` 当前 active。 |

本轮只重启设备，没有刷写分区或清除用户态数据。硬件和 fnOS 专有服务残留项仍需继续跟踪。本次 Wi-Fi、存储、WebUI 和 journald 结果不代表所有告警已经消除。

## 20:27 预加载 conntrack 模块后的重启复查

本次为 20:27 CST 启动的 `6.18.18.c1275-trim`，命令行含 `umi.policy=trial1` 和槽位摘要 `4e8d6145b5136e521a01f9aada0d7671274dd763aa566ce74dc2a247c004eebb`。当前 U-Boot `current.bin` 与 `confirmed.bin` 相同，仍运行已确认的 c1275 槽。此次只重启和检查，没有刷写 UFS、修改槽位或清除用户数据。

设备端完整 journal 快照于 20:40 CST 保存为 `/var/log/umi-c1275-post-cttimeout-followup-20261227.log` 和对应 JSON 文件。两者权限均为 `0600 root:root`。文本快照有 5,491 行、705,073 字节，SHA-256 为 `e51d32bf7b7c65e7d196a700457d412e74040d03f0c01ae52cf74bdefd47e3b9`。JSON 快照有 5,491 条记录、4,473,022 字节，SHA-256 为 `4d8cc7841e3db68e332334f304b00c28bc9e068a94b6293682101961a9aa7eba`。priority 3 有 547 条，priority 4 有 581 条，priority 5 有 158 条，priority 6 有 4,167 条，priority 7 有 23 条，另有 15 条未标 priority。记录数含内核调用栈和探测日志，不能等同于独立故障数。

20:46 复查时 `systemctl --failed` 与 `dpkg --audit` 均为 0。Wi-Fi 已连接 `TP-LINK_5002`，`/vol1` 由 Btrfs 读写挂载，WebUI `/login` 返回 HTTP 200。执行 `journalctl --rotate`、`--sync` 后，`journalctl --verify --quiet` 返回 0。

本次确认的修复是提前加载 conntrack timeout netlink 模块。镜像源码已加入 `etc/modules-load.d/90-umi-netfilter-cttimeout.conf` 和回归测试，设备上也部署了同一配置。新启动 journal 在 20:27:33 记录 `systemd-modules-load` 成功插入 `nfnetlink_cttimeout`。本启动 `Timeout policy base is empty` 为 0 条，模块当前仍在 `/proc/modules` 中。对应主机单测通过，退出码为 0。完整 NativeRootfs 测试在 Windows 主机上受符号链接和权限限制，不能据此记为整套通过。

| 类别 | 本次证据与处理判断 |
| --- | --- |
| `/dev/sdd` 块设备打开失败 | 20:28:00 的单条 `Can't open blockdev` 对应 UFS LUN 4，设备型号为 `SDINEDK4-256G`。fnOS `trim` 同时尝试将整盘 `/dev/sdd` 挂载到 `/vol00/SDINEDK4-256G_4`，退出码为 32，并逐个探测手机固件分区。整盘不是可挂载文件系统，分区表和 `/vol1` 均可用。这条消息与扫描器的整盘试挂载相符，不是 UFS 读错或 Btrfs 损坏。扫描器由 fnOS 专有二进制实现，尚未找到可配置的排除列表，因此没有修改设备扫描策略。 |
| UFS 文件系统签名探测 | 多个 Android 固件分区被 exFAT、F2FS、EROFS、ISO9660 和 FAT 探测。ISO9660 的 4 KiB sector 提示共 82 条。它们与启动期存储扫描一致，当前没有卷错误或挂载失败证据。没有屏蔽日志或修改分区布局。 |
| Samba 浏览器选举 | `nmbd` 在启动时约三秒输出 7 条 `WORKGROUP current master browser = UNKNOWN`。随后 `nmbd` 报告 ready 并保持 active，systemd 无失败单元。归类为启动期工作组选举状态，当前没有 SMB 服务失败证据。 |
| UPS 与电池事件 | `trim.sac` 于 20:28:19 发出一条 `UPS_ONBATT_LOWBATT`。同一启动的电池 sysfs 显示 88%、`Discharging` 且电池存在，PMIC USB 输入 online 但 Not charging。由此能确认设备当时在用电池，无法解释为何同一事件带有 low-battery 标记。NUT 按无 UPS 配置跳过。尚未找到厂商 SAC 的阈值或字段映射，不更改电源策略，也不屏蔽事件。 |
| NFS pNFS 辅助程序 | `nfs-blkmap` active，但启动时 `/run/rpc_pipefs/nfs/blocklayout` 尚不存在，产生一条打开 pipe 的提示。rpc_pipefs 已挂载，当前没有 pNFS mount 证据。保留可选 NFS 功能，不禁用 helper，也不伪造 pipe 路径。 |
| Nginx trusted proxy 配置 | 私有扩展两次提示缺少 `/usr/trim/etc/trusted_proxy_setting.conf`，WebUI 仍正常返回 200。未找到厂商格式定义。没有创建空文件，避免将未知格式写入活动配置。需要通过 fnOS 管理界面或厂商规则确认受信代理设置语义。 |
| `board.json` 条件跳过 | LED、PWM 风扇和 GPIO 三个服务因 `/boot/board.json` 不存在而按 systemd 条件跳过。当前没有 Umi 板级 JSON 或风扇硬件映射证据。此处避免执行未经映射的 GPIO 操作，不能把跳过日志当成服务故障。 |
| Trim 设备探测与监控 | 多个 fnOS 服务启动时共记录 13 条 `can not probe trim dev`，监控器有一条删除 `/vol1` 旧 watcher 失败提示。随后 journal 记录 `/vol1` 挂载注册，当前 Btrfs 卷正常。`trim` 与这些服务为闭源组件，且其中一条探测在启动数分钟后仍出现，不能只用启动排序解释。根因仍未确认。 |
| PCIe Wi-Fi | `cannot initialize host` 有 9 条，`vdda` 与 `vddpe-3v3` dummy regulator 提示各 10 条。之后 PCIe 链路和 QCA6390 成功枚举，Wi-Fi 已连接。缺少板级供电连接和驱动语义证据，未猜测电压或增加重试参数。 |
| DSI 时钟 | `clk-rcg2 update_config` 发生 3 次 WARN，CSOT 面板和桌面显示正常。保留为真实内核告警，仍需检查 rcg 时钟寄存器更新与面板时序。 |
| 其他驱动提示 | Type-C `tx_sig` 两条，Bluetooth IBS wake ACK 一条，UFS reference clock 回退默认值一条。相关硬件当前工作，尚无可安全应用的时序或供电修正依据。 |

当前可证实的修复仅包括 conntrack 模块提前加载。其余项目按上表保留为正常恢复后的探测噪声、可选功能提示、厂商配置缺口或待查硬件告警。本记录不代表所有内核和 fnOS 日志错误均已消除，也不替代后续冷启动、重复 OTA 与断电恢复验收。

## 20:51 NFS blocklayout 模块加载顺序复验

发现 `nfs-blkmap` 的缺失 pipe 并非无条件的厂商噪声。内核 block-layout 模块会在 rpc_pipefs 挂载时创建 `/run/rpc_pipefs/nfs/blocklayout`。模块文件在 c1275 的模块目录中存在，但开机时没有加载。已在 Umi rootfs overlay 新增 `etc/modules-load.d/91-umi-nfs-blocklayout.conf`，内容为 `blocklayoutdriver`，并在设备上安装相同配置。新增的 NativeRootfs 单测与 conntrack 配置单测均通过，退出码为 0。

20:51:35 CST 执行重启。新启动于 20:52:10 由 `systemd-modules-load` 加载 `nfnetlink_cttimeout` 与 `blocklayoutdriver`，随后 `/run/rpc_pipefs/nfs/blocklayout` 创建成功。`nfs-blkmap` 正常启动并保持 active，本次启动该 pipe 打开失败为 0。当前没有 NFS mount，因此这验证的是 helper 与内核 pipe 的启动集成，没有验证真实 pNFS 传输。

```umi-evidence
level: L3
claim: Umi c1275 启动按源码配置加载 conntrack timeout 与 NFS blocklayout 模块并创建 blocklayout pipe
result: PASS
date: 2026-12-27
environment: Xiaomi Mi 10 Umi CSOT，fnOS 1.2.1011，Linux 6.18.18.c1275-trim
origin: local
repository: Ben8368/sm8250-umi
branch: codex/wp13-ota-trial
source_sha: d6a89864d4b92cca114c8d1d17831bbf6a43b1a2
linux_sha: NOT APPLICABLE: 设备运行的 fnOS c1275 二进制包未提供可核实的 Linux source commit
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: Umi NativeRootfs modules-load overlay
toolchain: 设备 systemd 与 fnOS Python 3.11；本项为启动集成检查
config: `etc/modules-load.d/90-umi-netfilter-cttimeout.conf`、`91-umi-nfs-blocklayout.conf`；主机单测退出码 0
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮对话中的用户真机调试与启动授权
artifact_sha256: eb788bdef0b737d42303d48619711b749281315f0adc3ea81b5c6f02e9305738
commands: 重启、journalctl、systemd-modules-load、/proc/modules 与 /run/rpc_pipefs/nfs/blocklayout 检查
exit: 0
scope: 当前设备启动加载两个模块并创建 NFS blocklayout pipe；主机配置单测已运行
not_covered: 新镜像构建、真实 pNFS 传输、冷启动、断电恢复和其他内核配置组合
```

新启动完整 journal 保存为 `/var/log/umi-c1275-post-nfsblocklayout-20261227.log` 与对应 JSON 文件，权限均为 `0600 root:root`。文本快照有 4,053 行、445,713 字节，SHA-256 为 `eb788bdef0b737d42303d48619711b749281315f0adc3ea81b5c6f02e9305738`。JSON 快照有 4,053 条记录、3,102,885 字节，SHA-256 为 `2172210d397fc3f4111177092149bf1746d3f5f08907b8c6817dffc9114d7ce1`。priority 3 有 542 条，priority 4 有 571 条，priority 5 有 122 条，priority 6 有 2,779 条，priority 7 有 23 条，priority 1 有 1 条，另有 15 条未标 priority。唯一 priority 1 是诊断时 `sudo -n id` 无缓存凭证，不是系统服务或内核故障。priority 3 与 4 仍包含文件系统探测和内核调用栈，不等价于独立故障数量。

新启动的 `systemctl --failed` 与 `dpkg --audit` 仍为空，Wi-Fi、Btrfs `/vol1`、WebUI 与 NFS helper 均正常。`journalctl --rotate`、`--sync` 后 `journalctl --verify --quiet` 返回 0。OVS 的 `/etc/resolv.conf` 打开告警、dnsmasq 未使用的 `umiusb0` 接口告警和 Avahi chroot 告警在本启动均为 0。`Timeout policy base is empty` 也为 0。

| 仍需处理或保留的日志 | 本次实测 |
| --- | --- |
| UFS 自动探测 | 一条 `/dev/sdc: Can't open blockdev`。当前 `/dev/sdc` 映射到 UFS host `1d84000.ufshc` 的 LUN 4。`trim` 同时探测多个 Android 固件分区，延续前一启动的整盘和分区试挂载行为。数据卷挂载正常，未改扫描策略。 |
| Samba 浏览器选举 | 约三秒内 7 条 `WORKGROUP current master browser = UNKNOWN`，之后 `nmbd` ready 且 active。 |
| 电池/UPS | `UPS_ONBATT_LOWBATT` 再次出现 1 次。此时电池为 88%、Discharging、USB 输入 online 且 Not charging。设备在用电池可以解释 on-battery，仍无法解释 low-battery 字段。 |
| fnOS 专有配置与探测 | `trusted_proxy_setting.conf` 缺失提示 2 次，`can not probe trim dev` 12 次，`/vol1` watcher 清理提示 1 次。WebUI 与 `/vol1` 正常。当前证据不能确定厂商私有配置格式或 probe 返回字段，未写空配置，也未抑制这些信息。 |
| 板级配置条件 | LED、PWM fan 和 GPIO 服务仍因缺少 `/boot/board.json` 按条件跳过。未获得 Umi 对应板级配置，保持不执行未知 GPIO。 |
| PCIe 与显示时钟 | PCIe host 初始化失败 4 条，`vdda` 和 `vddpe-3v3` dummy regulator 各 5 条，之后 Wi-Fi 正常连接。DSI `clk-rcg2 update_config` 仍有 3 次 WARN，面板正常显示。供电和时钟参数未猜测。 |
| 其他驱动 | Type-C `tx_sig` 两条，Bluetooth IBS wake ACK 一条，UFS ref clock 使用默认 255 微秒一次。当前没有足够板级或寄存器证据调整它们。 |

DSI 进一步检查显示 DRM CRTC 正在 active scanout，模式为 `1080x2340@90`，mode clock 为 235,788 kHz。debugfs 的 `clk_summary` 显示 DSI PLL `dsiclk` 与 `pclk0` 为 83.119507 MHz，`byteclk` 为 62.339630 MHz。当前 clocks 经过 DSC 和不同 clock domain，不能把它们直接与 DRM mode clock 作等值判断。内核 WARN 的调用来自 RCG `CMD_UPDATE` 等待超时，现有代码轮询 500 次、每次 1 微秒后返回 `-EBUSY`。面板正常显示，但仍需读写寄存器与面板时序验证来判断是否硬件状态问题，不应只延长等待时间或屏蔽 WARN。

重启后 U-Boot `current.bin` 与 `confirmed.bin` 的 SHA-256 均为 `5c398bedb455c6614c05100a1229a58c42175b90704aaa8f63fe920b92f23909`，`previous.bin` 为 `6a3a204c57e1de2bd43fc4e834b69606786b467d61d6e561b004eb69baf91734`。本次仅重启，未执行 OTA 或刷写。

本次重启证明两个 modules-load 配置可在 Umi 的当前设备 rootfs 上按启动顺序生效。设备端配置是手工部署的运行时变更，尚未由新构建镜像安装，因此下一份镜像仍需单独构建与验收。当前 c1275 槽仍为 confirmed。

## 21:13 debugfs regmap 读取 Oops 及恢复状态

为继续分析 DSI `clk-rcg2` WARN，我读取了 `/sys/kernel/debug/regmap/af00000.clock-controller/registers`。该读取触发 kernel Oops，时间为 21:13:51 CST。实际执行进程为 `grep`，调用路径为 `regmap_map_read_file`、`regmap_read_debugfs`、`regmap_read`、`regmap_mmio_read` 到 `regmap_mmio_read32le`。故障为对虚拟地址 `ffff800081ce0000` 的 translation fault。此 Oops 是本次诊断读取直接触发，不能归入原有启动告警；此寄存器文件已停止访问，尚无源码修复。

设备当时 `panic_on_oops=0` 且继续运行。21:15 检查时 SSH、Wi-Fi、Btrfs `/vol1`、WebUI、systemd failed units 与 dpkg audit 均正常。Oops 后确认 `current.bin` 与 `confirmed.bin` 仍相同，SHA-256 为 `5c398bedb455c6614c05100a1229a58c42175b90704aaa8f63fe920b92f23909`。随后于 21:16:12 CST 重启以清除被 Oops taint 的运行内核，没有刷写或改变槽位。

Oops 启动的完整 journal 快照保存在设备 `/var/log/umi-c1275-debugfs-regmap-oops-20261227.log` 与对应 JSON 文件，权限均为 `0600 root:root`。文本快照有 6,468 行、902,545 字节，SHA-256 为 `6ba7cbb63433f6745a0d720728a852607974effb14c627618853c07098db2110`。JSON 快照有 6,469 行、5,372,473 字节，SHA-256 为 `062faccb2f0c41e0962bc9eed07cccf63e3fef6af4607146a4ca1d425e62cdb8`。

截至本记录更新，恢复重启后无法从当前主机重新连接设备。USB 管理地址 `172.16.42.1` 和上次 Wi-Fi 地址 `192.168.68.182` 的 SSH、WebUI 端口均不通，主机也没有发现该手机的 RNDIS、ADB、fastboot 或串口设备。无法据此区分物理 USB 离线、系统启动未完成或网络未恢复。重启前槽位为 confirmed c1275，重启后的设备状态和新 journal 尚未验证。后续任何刷写或槽位操作都应等设备重新可达后再进行。

## 11:30 本机诊断归档全量复核

本机保留的 11:30 fnOS Debug Log 包有 71 个成员，其中 56 个日志文件，共 4,134,362 字节。原始压缩包 SHA-256 为 `79eb370a92af541c5803f8cabd7d9417f2f4c88e4ff209490f7a98d4047d30d6`。另外逐行读取了 4,029 行的 c1275 system journal 和 2,406 行的 kernel log，摘要分别为 `06b1bfdd69a48ad7627e70381e731a959ec00ec5175c4b6d74e439a2cb341ab8` 与 `4d65d998df405a00210bcc2e174eeaf15771ae0ce5c51e0cd9e56baa49c967cb`。归档中含历史服务日志和账户活动，仅在本机审阅，没有把原始日志或私人路径复制到仓库。

`journal-all.txt.gz` 解压后有 33,473 行，时间范围从 2025-06-26 到 2025-11-30，SHA-256 为 `df6b7655048dd18d85a825b6116379c1c10a3c482d01d6599413e200ade1b588`。`var-and-fnos-logs.tar.gz` 包含当时的系统日志、更新管理器日志和 U-Boot 安装记录，SHA-256 为 `9dcd9755510b1d30a39fff73323f4aa150b75d7e37a0b990f3970a042e18f2a2`。该组日志覆盖 2025 年 11 月的 c1193 用户态。2026 年 12 月最后一次 c1275 重启后的现场日志单独保存在设备上。

| 日志项 | 全量复核 | 判断与后续 |
| --- | --- | --- |
| 更新管理器 | 旧包的 `updatemgr/info.log` 有 52 条记录，`error.log` 有 108 条。所有错误都是当时更新端点 DNS 查询因网络不可用而失败，升级器继续以离线降级模式运行。 | 这段日志没有记录 c1193 → c1275 内核包事务。后续真实 WebUI OTA 有单独证据。当前重启后的更新器日志尚未从设备取回。 |
| U-Boot 初始登记 | 旧包的 `umi-uboot-slot.log` 记录 `umi-ota-enroll` 读取 `current` 槽文件时收到 `EIO`。同一归档里未找到对应 UFS 块 I/O 错误。登记代码在读取及校验 current 完成前不会改槽。 | 后续 20:51 检查确认 current 与 confirmed 摘要相同，真实 c1275 启动确认也通过。源码现已对 enroll 的 `EIO` 加入最多三次重试，持续失败仍保持原槽并返回错误。本机注入瞬时和持续 `EIO` 的实际 helper 调用均通过。原设备镜像尚未包含新逻辑，历史 `EIO` 的发生时间和底层根因仍未知，设备恢复后需核对槽、存储错误计数和完整 journal。 |
| Nginx 502 与人脸服务 | Debug Log 历史访问记录有 2,745 次 HTTP 502，来自 c1193 时代的归档包；归档里的日历年份受首启时钟恢复影响，不能据此确认发生在 2025 年。`face_det` 有 7,246 条 `20402` 回调错误，也来自该旧服务日志。 | 这些不属于当前 c1275 启动，这一判断依据是归档包和服务身份，不依赖不可靠的日历年份。2026-12-27 访问日志的静态页面请求成功，`/login` 后续检查为 HTTP 200。旧用户数据路径和请求内容没有复制进本记录。 |
| 首启服务配置 | 更新前后启动日志记录了 Docker 尚未选定数据根、共享服务在数据卷建立前找不到共享卷，以及部分可选服务单元不存在。 | `/vol1` 后续以读写方式挂载，Docker 仍需用户明确选择数据根。可选服务缺项不等同于 systemd 单元失败。 |
| UFS 磁盘事件 | 归档中 2025-11-29 的启动日志多次显示 eventlogger 无法解析 UFS `FoundDisk` 事件，序列号字段含无效文本编码。块设备仍被内核枚举，后续 Btrfs 数据卷可挂载。 | 影响事件记录。当前证据未显示 UFS 数据故障。fnOS 事件生产者或解析器的私有实现未知，不伪造序列号、不在内核里改设备身份。需要取得有效 UFS 标识并定位 JSON 字段来源后再修。 |
| 硬件资源监控 | `resmon_service` 历史日志反复报告 CPU/GPU 型号表、静态信息和对 UFS 执行 SMART 查询的解析问题。 | 这些记录体现 Umi 的厂商用户态硬件映射缺口。未发现与之对应的 failed systemd unit，也没有足够接口资料安全生成私有配置。功能状态保留 UNKNOWN。 |
| Nginx 配置提示 | 当前启动出现 `trusted_proxy_setting.conf` 缺失和新版 Nginx 的旧式 HTTP/2 指令提示。请求根路径会收到目录索引拒绝，`/login` 正常。 | 配置格式由 fnOS 私有模块读取。没有写入猜测格式的空文件，也没有改写厂商 Nginx 配置。 |
| 电池与 UPS | 用户态记录 `UPS_ONBATT_LOWBATT`，同期电量约 88%，USB 输入在线且未充电；NUT 后续按无 UPS 配置跳过。 | 低电量字段仍与遥测矛盾。没有调整阈值或伪造 UPS 配置，需在设备恢复后取得同一时刻的 PMIC、UPower 和 trim_sac 原始字段。 |

内核侧仍以 21:13 之后的现场记录为准，DSI RCG 超时 WARN、PCIe dummy regulator 与重试、一次 DPU frame event overflow、Type-C 与 Bluetooth 状态记录，以及 UFS reference clock 默认值没有获得安全的板级修复依据。大批 exFAT、FAT、EROFS 和 ISO9660 提示来自厂商对 UFS 分区执行格式探测。当前根卷正常挂载，没有日志证明这些不匹配探测导致数据损坏。`debugfs/regmap` 读取造成的 Oops 已单独归因为本次诊断操作，不和启动期内核告警合并。

稍后的 20:51 设备复查确认 `/vol1` 为读写 Btrfs，Wi-Fi 与 WebUI 可用，失败单元和 dpkg audit 为空，NFS blocklayout helper 已获得内核 pipe。OVS resolver、未使用 USB 接口和 Avahi 启动告警在该次启动为 0。以上是该次设备现场结果，两个 modules-load 配置仍是手工应用，尚未随新镜像构建复测。

截至本次复核，Windows 主机的仓库和文档门禁通过。U-Boot OTA 相关定向单测为 70 项，其中 29 项 Linux 专用用例跳过。新增的 transient `EIO` 重试和 fail-closed 回归属于该 Linux 专用组，本机未由 unittest 执行，另用注入式 Python 调用验证了 retry 和 fail-closed 两条路径。fnOS 脚本全集运行 168 项，21 项因 configfs 符号链接、Linux 专用 `termios`/`O_NOFOLLOW`、权限语义或外部系统工具缺失而报错，45 项跳过，没有断言失败。Linux builder 回归尚未运行。最后一次 21:16 重启后的设备和完整 journal 仍不可达，OTA 新镜像构建及真机复验未完成。

## 首启时钟与全新刷写范围更正

日志中的 2025 年墙上时钟是启动初期未与 NTP 对齐的时间。首启时系统先恢复本地记忆的时间，`systemd-timesyncd` 在网络起来后才完成 NTP 同步。12 月 27 日 c1275 启动日志随后出现 `2026-12-27 12:22:50` 的同步时间。因此，NTP 前 App Center/TLS 的时间相关失败不能按实际发生日期解读，也不能作为 OTA 时间线。保存的启动时间、单调时间和设备墙上时间应分开看。

全新 c1193 包的 `rootfs.img` 为 10,902,044,672 字节（约 10.9 GB），而首启现场 `/dev/sda34` 为 68,719,476,736 字节（64 GiB），`/dev/sda35` 为 174,247,116,800 字节（162.28 GiB）。修正版 `rootfs.simg` 只含 2,661,632 个 4 KiB block，163 个 RAW chunk，0 个 `DONT_CARE`。这证明镜像自身展开字节与 raw 完全一致，不证明目标分区的剩余尾部或 sda35 已清零。Fastboot 日志记录写入 `userdata` 成功，但没有对 sda35 或完整磁盘执行清除。

首启 monotonic 约 68 秒时，systemd-udevd 启动 `/usr/sbin/mdadm --incremental --export /dev/sda35 --offroot --udev`。约 128 秒 `systemd-udev-settle` 超时，约 188 秒该 worker 被杀。同期 `zfs-import-cache.service` 与 `trim_nic_name_consistency.service` 依赖失败。现场 `lsblk` 显示 sda35 是 Linux RAID GPT 类型分区、文件系统探测结果为空。现存完整采集文本记录了后续人工运行 `mdadm --examine /dev/sda35` 的命令，但没有保存它的标准输出，所以无法确认旧 MD superblock 是否存在，也不能把扫描超时直接归因于残留数据。

同一启动约 10 小时后，fnOS 日志记录对 `/dev/sda35` 执行 `mdadm --create /dev/md0 --metadata=1.2 --level=1 --raid-devices=1`。真实 c1275 OTA 后启动日志又记录 md0 单盘阵列活动、LVM 识别 PV 和 Btrfs `/vol1` 挂载。这证明存储阵列后来可以被创建并装配，不证明当时 WebUI 完成了建卷，更不替代卷写入、读回和重启持久性验收。

后续调试须同时覆盖两个独立问题：在授权的完整清理流程中实际覆盖本次验收要求的旧用户数据范围，并保持新镜像只有 c1193 初始槽。实时采集首启的 mdadm、udev-settle、Wi-Fi 接口和网络服务状态。不能为消除该等待而全局禁用 mdadm 自动装配，因为 OTA 后的 `/vol1` 启动依赖阵列装配。2026-12-27 21:16 重启后设备仍无法从主机网络或 USB 枚举到，以上现场无法继续真机操作，需设备恢复可达后复测。

## 22:39 全清刷写后的恢复启动补记

22:39 CST，用户将设备送入 Fastboot 后，按已授权流程先执行 `fastboot erase primary` 与 `fastboot erase userdata`。两项擦除及随后 `dtbo → boot → userdata → reboot` 均返回退出码 0。此处 `primary` 是本机 GPT 中 sda35 的名称。Fastboot flash 前仍打印 `fetch:super ... unknown command`，但每个目标分区的写入均为 `OKAY`。写入镜像和实际日志位置见[全清 c1193 重刷记录](uboot-clean-c1193-reflash-20261227.md)。

22:44 后串口确认设备启动 `6.18.18.c1193-trim`，根为 Btrfs，NCM/ACM、`trim_init`、`trim_nginx` 和 `usersrv` 依次进入 active。首启 setup 网络为 `172.16.42.1/24`。多个后续 `UMI_BOOTLOG/1` 摘要报告 `recent_kernel_warnings=120 usb=0 storage=0 display=0`。这是摘要计数，仍需完整 journal 核验首轮 `mdadm --incremental` 与 `systemd-udev-settle` 是否恢复。

设备 WebUI 当前显示首启管理员表单，SSH 尚未开放。管理员创建完成前，完整日志、无线连接、存储向导和数据卷写入验收均未运行。此前 21:16 重启后不可达的状态已由本次 Fastboot 刷写取代，不能把旧状态当作当前设备状态。
