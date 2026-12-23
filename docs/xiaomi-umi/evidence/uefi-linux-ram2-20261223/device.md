# Umi CSOT 从 RAM FAT 经 EFI 到 Linux PID 1

2026-12-23。范围仅限 [RAM2 候选](README.md) 的一次真机临时启动，未刷分区。沿用 [RAM1](../uefi-linux-ram1-20261223/device.md) 的内核，改用清除外层 FAT 地址的 FDT 副本、独立 initramfs 和 efi=noruntime。

主机 UTC+8 10:26:30 开始采集并发送镜像，10:26:33 Fastboot 确认启动。启动前确认单一目标、umi、已解锁、bootloader Fastboot。10:26:43 COM7 连接，10:27:17 断开，Windows 断开时记录 ClearCommError。随后原系统的 USB 日志接口重新枚举，记录到 7.3.10-csot-sm8250。

原系统恢复后经 SSH 只读取得归档 console-ramoops-0，远端和本地 SHA-256 均为 `ef53cbe0aa3098267b7c30d61ace405f0796d4397b089bf1953ad3c8b15218d3`，共 59949 字节。记录含 Run /umi-efi 和 EFI_RAM2 pid=1。 探针到达重启时限，内核随后记录 Restarting system。

## 判据与观察

USB 收到同一次启动的 17 份完整报告。按 UMI RAM-only probe 和 UMI_PROBE_REPORT_END 定界，逐帧验证内核、内核包摘要、proc 和 sysfs 挂载、Project Silicium EFI 2.7、fastrpc 与以下 PID 1 标志。

```text
UMI_PROBE: EFI_RAM2 pid=1 cmdline=yes sysfs=yes chosen=yes outer=no
```

cmdline 确认 umi_efi=ram2，sysfs 确认 EFI 目录，chosen 确认 EFI 系统表、内存图起点和大小属性非空，outer 确认不存在 ABL 的两个 initrd 边界属性。Linux 报告 fastrpc 使用 [0xde000000, 0xe0000000) 的可复用 32 MiB 池。末帧显示 ACM 已绑定且 USB 已配置，DSI-1 已连接并启用，CSOT 1080×2340、90 Hz，亮度 1500/2047。显示结果来自内核和 sysfs，未测物理画质或持续刷新率。

本地 out/uefi-efi2/device 保存原始证据和校验脚本。usb.raw 共 213394 字节，SHA-256 为 `608fdd78a94e42e0ea00a87f22386ac66c743ac238b2ea5a4a3f77f32d7691c8`。usb.raw.events SHA-256 为 `641aa2d78615f1f3a3ac3669d55795533d7fb5bfff69a6ce5b79702ac92eb934`。末个完整报告从起始标记到结束标记的 SHA-256 为 `8af60aea7340063050b5b1a7c1f878c16d11ba3bf4336350422943ee090abddb`。

```umi-evidence
level: L3
claim: Umi CSOT 使用 RAM2 经 EFI 启动 Linux 6.18.65 和独立 initramfs，运行 /umi-efi 为 PID 1 并通过 USB ACM 回报
result: PASS
date: 2026-12-23
environment: Windows PowerShell, Fastboot 37.0.1, pyserial 3.5, Project Silicium EFI 2.7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: 5b59f27a537774ce2322610b96a40d2d80f878aa
linux_sha: 4700e3adf3b24b39dd4929e9c6d62811ba3ccea8
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64, 6.18.65-csot90-sm8250 内核包 5971a185589196093eb6894a936f4ddf91ce5cafcf2d55023b52130a3fbce54f
toolchain: clang 18.1.3, Python 3.12.3, mtools 4.0.43, dosfstools 4.2
config: source.patch SHA-256 b65b9b88d185485543e328347b30b5ba6dc5829c4590eee89fe3e3970c1e2e87，构建与输入见同目录 README，rdinit=/umi-efi umi_efi=ram2 efi=noruntime
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本次会话询问单次 RAM2 临时启动后，用户回复已经手动进入 fastboot。直接从 Fastboot 执行一次
artifact_sha256: d21043f2828c7cde022b64a080523c15ecc30c90795b9aca9847bf95a1481371
commands: capture-usb-console.py usb.raw, fastboot boot Umi-Linux-EFI-RAM2.img, python -B out/uefi-efi2/device/verify.py
exit: 0
scope: 退出码对应 Fastboot 和主机逐帧校验。持续采集器由主机停止。手机内核、探针 PID 1、EFI 标志和 USB 回报由该次采集证明
not_covered: ExitBootServices 单独返回值、完整最终内存图、EFI 运行时服务及其复位修复、经 EFI 启动 fnOS、持久安装与 OTA
```
