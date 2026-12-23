# Umi EFI Runtime 复位首轮

日期：2026-12-23

范围：首版 MMIO Runtime 映射候选的主机构建、QEMU 和 Umi CSOT 临时启动。内核复用 [7.3.10 通用构建](../uefi-linux-73-20261223/README.md)。

新 FD 将七个 4 KiB 页发布为 `EfiMemoryMappedIO`、`EFI_MEMORY_RUNTIME`、`EFI_MEMORY_UC`。原版候选要求虚址切换事件已执行才允许 Runtime MMIO。QEMU virt 使用其独立固件启动到 PID 1，启用 Runtime，在 40.849922 秒记录 `umi_efi_reset` 后以 0 退出，未见 `umi_restart_fallback`。QEMU 没有执行 Umi 复位库。

Umi 在 UTC+8 12:11:57 完成 Fastboot 临时启动。COM7 于 12:12:07 连接，12:12:41 断开。17 份完整帧报告 Runtime 已启用，75 条 EFI 描述符中六条 MMIO 描述符合计覆盖七页。21 个固定保留区通过，fastrpc 在 `[0xde000000, 0xe0000000)` 分配 32 MiB。COM11 于 12:13:05 枚举原系统，确认原机 `7.3.10-csot-sm8250` 启动并归档 `console-ramoops-0`。

只读回收的 ramoops 为 76,217 字节，远端与本地 SHA-256 均为 `925deebfac22ad95041627b5ba9e1c256f378b9c584e936eb10cd2a08e428c2e`。37.113346 秒进入 `virt_efi_reset_system`，37.120245 秒进入 `do_kernel_restart`。日志未见分页异常。EFI 调用返回后实际执行了 Linux 后备路径，首轮 EFI 独立复位失败。主机与原系统时钟不同步，通过本次启动、专用命令行、跟踪点和归档事件归属日志。

本地 `out/uefi-linux-73-runtime/` 保留原封装回读、归档 DTBO index 11 预检、主机夹具、构建报告、QEMU 和设备原始数据。FD SHA-256 `9f32f9a4df905cf1f8bd21d0622a02050482c6e851bcfc73d1e765295975663e`，QEMU FAT SHA-256 `fcc87562763887db38319f50ee42ed685a12b4b06b123585c6c4fab79843ad12`。

```umi-evidence
level: L3
claim: Umi CSOT 用首版 Runtime 候选完成 EFI ResetSystem 冷重启
result: FAIL
date: 2026-12-23
environment: Windows PowerShell、Fastboot 37.0.4、Linux 7.3.10、Project Silicium EFI 2.7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-linux-73
source_sha: b1552462b6171a05b76e6f32f1622b7468d8dc16
linux_sha: ea5adf2e9e933a41805de530979d773340ee0cc0
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: generic CSOT，umiLinux DEBUG CLANGPDB AARCH64
toolchain: GCC 13.3.0，clang 18.1.3
config: source.patch SHA-256 60aac6fcb281e45e24ce531f49a8f32460537d2e77ca7f7725e1ad3db27fc173，efi=debug tp_printk
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本次会话用户明确授权 Fastboot 验收并确认设备处于 Fastboot
artifact_sha256: da1282b4abb3de09bf052db651b911d3a03b9a81d5748047e5e807ce4c119d81
commands: fastboot boot，capture-usb-console.py，verify.py，SSH 只读取得 ramoops 及其 SHA-256
exit: 0
scope: Fastboot、USB 报告校验和日志读取均通过。EFI 入口返回，Linux 后备重启恢复已安装系统
not_covered: 热复位、关机、MEMRSV 样本、经 EFI 运行 fnOS、持久安装、OTA
```
