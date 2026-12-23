# RAM1 在 Umi 的内核接管与解包失败

2026-12-23，范围限于 [RAM1 主机构建](README.md)对应的一次 CSOT 真机 RAM 启动。没有执行分区刷写。

## 手机证据

Fastboot 37.0.1 识别到单一目标，product=umi、unlocked=yes、is-userspace=no。主机 UTC+8 10:13:04 开始采集和传输，10:13:06 收到 Booting OKAY。10:13:51 COM11 枚举为原系统日志接口。USB 没有捕获 RAM1 报告。当前 7.3.10-csot-sm8250 日志中出现 UEFI not found、DTBO 11 和 systemd-pstore 归档 console-ramoops-0。该系统的 fastrpc 起点 0xfdc00000 不属于本次 EFI 内核。

通过 SSH 只读取回 /var/lib/systemd/pstore/console-ramoops-0，远端和本地 SHA-256 均为 `e566a0617b954f484cbbed72fce238cb3dfa60eadbb0c404e74dad732b47bd90`，63234 字节。文件 mtime 为 2025-06-26，与本次主机时间不符。归属依据是本次归档事件、EFI 厂商、精确内核版本及专用命令行组合。原始归档、USB 数据、事件、Fastboot 返回值和完整摘要清单位于本地 out/uefi-efi1/device，使用 collected.sha256 复核。

- 0 秒显示 6.18.65-csot90-sm8250、EFI v2.7 by Project Silicium、EFI INITRD 表、rdinit=/umi-efi 和 umi_efi=ram1。Linux 为 fastrpc 创建了 32 MiB 可复用 CMA 池 [0xde000000, 0xe0000000)，满足 4 MiB 对齐。此前 v4 审计只预测可用窗口。
- 0.822616 秒解包报告 invalid magic，随后释放 81920K initrd 内存，与外层 FAT 大小一致。2.327677 秒 /umi-efi 检查返回 -2。2.730700 秒发生 VFS unknown-block(0,0) panic。12.749433 秒报告 EFI runtime service 分页异常。无法根据此记录确定最终复位路径。
- RAM1 的 EFI 表保留了 ABL 指向 FAT 的 /chosen/linux,initrd-start 和 linux,initrd-end。QEMU virt 注入相同大小的范围和 FAT 后重现 /umi-efi 缺失及 VFS panic。原先没有这对属性的 virt 正例未覆盖该条件。

```umi-evidence
level: L3
claim: Umi RAM1 通过 EFI 运行到 Linux 6.18.65，内核实际分配 32 MiB fastrpc
result: PASS
date: 2026-12-23
environment: Windows PowerShell, Fastboot 37.0.1, pyserial 3.5, SSH 只读归档，Project Silicium EFI 2.7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: 5b59f27a537774ce2322610b96a40d2d80f878aa
linux_sha: 4700e3adf3b24b39dd4929e9c6d62811ba3ccea8
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64, 历史 CSOT90 内核包 5971a185589196093eb6894a936f4ddf91ce5cafcf2d55023b52130a3fbce54f
toolchain: clang 18.1.3, Python 3.12.3, mtools 4.0.43, Linux GCC 13.3.0
config: RAM1 source.patch SHA-256 742b10ffaa2ac87165f1068521180e38755fdc6aae1b8e5968a4112f9c4a5db8，构建清单见同目录 README
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 2026-12-23 本次会话询问一次 RAM1 临时启动后用户回复已经进入 fastboot，随后提供 SSH 读回条件
artifact_sha256: 67a124b99b626c46e97eff6dfcacf24076331c91bd213c7689fbf62ea07f6946
commands: capture-usb-console.py usb.raw, fastboot boot Umi-Linux-EFI-RAM1.img, SSH stat/sha256sum/cat console-ramoops-0，主机复核摘要及日志
exit: 0
scope: 退出码对应 Fastboot 与 SSH 读回核验。持续采集器由主机结束。内核接管及 fastrpc 由 ramoops 证明
not_covered: ExitBootServices 返回值、完整最终内存图、PID 1、EFI 运行时可靠性、fnOS 经 EFI 启动和 OTA
```

```umi-evidence
level: L3
claim: 同次 RAM1 启动解包独立 initramfs 并运行探针 PID 1
result: FAIL
date: 2026-12-23
environment: 上述 Umi CSOT 和 RAM1
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: 5b59f27a537774ce2322610b96a40d2d80f878aa
artifact_sha256: 67a124b99b626c46e97eff6dfcacf24076331c91bd213c7689fbf62ea07f6946
commands: 同次启动的 console-ramoops-0 检查
exit: NOT APPLICABLE: 内核 panic，无独立进程退出码
scope: 解包失败、rdinit 缺失和 VFS panic，随后 EFI runtime service 分页异常
not_covered: PID 1 后续行为及复位机制
```
