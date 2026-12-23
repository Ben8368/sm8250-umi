# UEFI v3 保留区审计 · 2026-12-22

## 范围与结果

在 Umi CSOT 上分两轮执行 v3 临时启动，均未刷写或修改分区。首轮用户授权 RAM 临时启动，提供屏幕 ID `0000000097B79E13`。修正版经用户再次授权后临时启动，屏幕提供 ID `0000000073AAC6A2`。两轮均通过完整 USB 帧校验。修正版 21 个固定元组全部通过，审计为 PASS。

首轮回放校验器退出码为 0。ABL 与 EFI 树地址不同、内容相等，各 527713 字节，树 CRC32 为 `F96F6E5C`。每棵树有 3 个 RAM 元组、21 个固定元组、1 个动态申请、0 个 MEMRSV，4 个固定元组存在内存图差异。

| 固定元组（左闭右开） | 首个异常页 | 实测问题 |
| --- | --- | --- |
| 0x80000000–0x80600000 | 0x80000000 | M1-gap |
| 0x80b00000–0x85e00000 | 0x80b00000 | M1-gap |
| 0x80600000–0x80860000（xbl-aop） | 0x80800000 | M1-gap |
| 0x9e300000–0x9e400000（dfps-data） | 0x9e300000 | M3-type，实测 EfiReservedMemoryType，探针要求 EfiBootServicesData |

IPC SHM 和 BOOT INFO 的 no-map 页面通过。fastrpc 显示 reusable 动态申请 32 MiB，未验证分配与放置。每个失败元组只报告首个异常页，不能据此推断整个区间均有缺口。

## 输入与本地实物

记录器仅替换历史 publication wrapper 的 FAT 应用，保留其 BootShim、FD 和静态 DTB。构建输入及 L2 验证见本地 out/uefi-m1/README.md。未启动 Linux EFI Stub 或调用 ExitBootServices，R-003 继续开放。

- 记录器 SHA-256 为 `71f88d85c89e7dc763b5318b9ed4b95bf1dd5a983897d64fd6502e1e1d73184d`。
- 读取器 SHA-256 为 `ff8e0609216cf8ea56c4f9067416161cd63d55a513047db37ed87ce774213b13`，复用 Linux `4700e3adf3b24b39dd4929e9c6d62811ba3ccea8`，CSOT90 历史内核包 `5971a185589196093eb6894a936f4ddf91ce5cafcf2d55023b52130a3fbce54f`。
- 原始 USB 字节、事件、Fastboot 日志和校验结果保留在本地 `out/uefi-m1/device-20261222-174424`，不提交私有原始日志。
- 原始 USB SHA-256 为 `cbc5834211c4bb917b0e0164de288ff9cab8c62d86fad433dfd8e1a103e48bc3`。
- 解码报告 SHA-256 为 `84f0bcb71c7d90eb1c74017f9142e951544fb8f39ebb7615c2e91ca90cf9b7eb`。

```umi-evidence
level: L3
claim: Umi CSOT 首轮 UEFI v3 诊断及完整 USB 帧回放
result: PASS
date: 2026-12-22
environment: Windows PowerShell, Xiaomi Mi 10 Umi, USB ACM COM7, bootloader Fastboot
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: a1e84db9fe5289b8a3e4878e1ca79651f4a70470
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64, historical wrapper and v3 diagnostic application
toolchain: fastboot 37.0.4-17106620, Python 3.14
config: v3 recorder SHA-256 71f88d85c89e7dc763b5318b9ed4b95bf1dd5a983897d64fd6502e1e1d73184d
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: current conversation authorized temporary boot; screen ID 0000000097B79E13
artifact_sha256: 71f88d85c89e7dc763b5318b9ed4b95bf1dd5a983897d64fd6502e1e1d73184d
commands: capture-usb-console.py; fastboot boot recorder; fastboot boot pstore reader; verify-fdt-replay.py
exit: 0
scope: temporary probe boot and complete frame retrieval, with four fixed tuple mismatches
not_covered: corrected FD, dynamic placement, MEMRSV sample, user-confirmed physical warm-reset button, Linux EFI Stub, ExitBootServices, kernel handoff
```

## 后续主机侧修正

依据四类运行时首个错误页，在固定固件内存表中加入四个仅建立保留资源 HOB 的区间，并将 DFPS 保留区改为 Boot Services Data。投影回归直接编译生成的 Umi 内存表，确认 4 个新区间对齐且表中条目无重叠，并在从 v3 读取的 FDT 上复现原始表的 4 项失败和修正表的 0 项失败。此验证覆盖表定义和扫描夹具，不能证明 DXE 运行时 `GetMemoryMap()` 已变化。

修改后的隔离源码副本完成 UEFI 构建和 QEMU EFI、回放、横屏回归。FD SHA-256 为 `cdb0484b52424e0300c35527bfbd88b21ea8983ac3dbee3b27a3cac8ca63f0a9`。随后打入已测试 Fastboot wrapper，并在手机启动复测，见下节。

随后将修正版 FD 和 relay EFI 应用封装到已实测 landscape wrapper，并通过 DTBO 第 11 项保护预检。下一节记录其获授权的设备 RAM 启动。

## 修正版真机复测

修正版 `fastboot boot` 返回 OKAY。USB 记录器预先启动，COM7 于 18:12:54 +08:00 连接。屏幕 ID `0000000073AAC6A2` 的帧长为 2676 字节，帧 CRC32 为 `F986C0A6`。校验器退出码为 0，文本 SHA-256 为 `949c6f9f503124a95c5f7a27f4499b007ccb557b850975bf8f66d7363848e8a4`。

修正版 ABL 与 EFI 树各 527713 字节，树 CRC32 为 `01AEF465`，地址不同且内容相等。两棵树均报告 3 个 RAM 元组、21 个固定元组、1 个动态申请和 0 个 MEMRSV，固定元组错误数为 0，结论为 PASS。

对两轮原始帧重新校验并比较，RAM 范围和 21 个固定区间键一致。三个原 M1-gap 与 DFPS 的 M3-type 均变为 OK。跨轮整树 CRC 不同。

- 修正版原始 USB SHA-256 为 `6a271585ca22faee6c094eb4f8bc5071563bfb309bb7f6480bc265eb88434f5f`。
- USB 事件日志 SHA-256 为 `24c96b67079b2b6d043ecf058d5bfe42ba14c37cdf286d1380e6d5a897a276d3`。
- 镜像内容复核及两轮比较日志位于本地 `out/uefi-m1/device-20261222-181008`。

修正增加 4 个仅建立保留资源 HOB 的固定区间，没有把缺口登记为可分配内存。DFPS 改为 Boot Services Data。主机投影测试从修正表和实测包装器静态 DTB 找到满足大小、对齐和 alloc-ranges 的 32 MiB 候选，并检测到人为构造的末页冲突。这不证明 DXE 实际执行了动态分配、碎片条件可用或 UEFI 已分配该地址。真机 v3 回放单独确认了修正后的退出前 EFI map。

主机已观察到 Fastboot，但用户没有单独确认实体音量键温复位过程，因此不把它记录为按键验收。本任务没有启动 Linux EFI Stub、调用 ExitBootServices 或验证内核接管。R-003 继续开放。

```umi-evidence
level: L3
claim: Umi CSOT 修正版 UEFI v3 诊断临时启动、完整回放及退出前固定保留区审计
result: PASS
date: 2026-12-22
environment: Windows PowerShell, Xiaomi Mi 10 Umi, USB ACM COM7, bootloader Fastboot
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: a1e84db9fe5289b8a3e4878e1ca79651f4a70470
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64, tested landscape wrapper with corrected FD and relay
toolchain: fastboot 37.0.4-17106620, Windows PowerShell 7.7, Python 3.14.2, EDK2 clang 18.1.3
config: wrapper static DTB SHA-256 ebce30e2eb15bb777602c41bc25a44ecc455b34b6453cb582e4b69c18d7ad2f4
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: current conversation authorized corrected image RAM boot; screen ID 0000000073AAC6A2
artifact_sha256: 25d3aea09ad89a6355571d988dbb493b67d26489b26ee6028462c323c0ed4981
commands: fastboot getvar; fastboot boot corrected image; capture-usb-console.py; verify-fdt-replay.py usb.raw 0000000073AAC6A2 usb.fdt.txt
exit: 0
scope: temporary boot, frame ID/length/CRC, equal ABL and EFI trees, 21 fixed tuple checks against pre-exit EFI map
not_covered: actual fastrpc placement, handset MEMRSV sample, separately confirmed physical warm-reset button, Linux EFI Stub, ExitBootServices, kernel handoff, fnOS, OTA
```

```umi-evidence
level: L2
claim: UEFI 固件新增 Umi 保留区表的构建、投影回归和 QEMU EFI 诊断回归
result: PASS
date: 2026-12-22
environment: Windows 11 with WSL2 Ubuntu 24.04 x86_64; QEMU 8.2.2 virt
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: a1e84db9fe5289b8a3e4878e1ca79651f4a70470
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64
toolchain: clang 18.1.3; pinned EDK2 Python tools; GCC 13.3; QEMU 8.2.2
config: generated overlay-manifest.json records the added include SHA-256 90ce62828efdca92e24eeb85368979adc67fa890972532b25a08fc3043ea6b0d
artifact_sha256: cdb0484b52424e0300c35527bfbd88b21ea8983ac3dbee3b27a3cac8ca63f0a9
commands: build-linux-ram-experiment.sh; test-fdt-reservations.py; test-relay-board.py; test-fdt-replay.py; test-diagnostics-qemu.sh
exit: 0
scope: 固件 FD 构建、实际表投影和合成 EFI 环境回归
not_covered: 新构建应用的手机启动、DXE 实时内存图、ExitBootServices、Linux 接管
```

```umi-evidence
level: L3
claim: Umi 临时执行 v3 EFI 探针并通过 USB 取回本轮完整审计帧
result: PASS
date: 2026-12-22
environment: Windows 11 PowerShell 7.7, physical Umi, USB ACM COM7
origin: local
repository: Ben8368/sm8250-umi
branch: codex/uefi-reservation-audit
source_sha: a1e84db9fe5289b8a3e4878e1ca79651f4a70470
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
linux_sha: 4700e3adf3b24b39dd4929e9c6d62811ba3ccea8
profile: umiLinux DEBUG CLANGPDB AARCH64, historical wrapper FD with newly built relay application
toolchain: clang 18.1.3, edk2-pytool-library 0.23.18, edk2-pytool-extensions 0.31.7
config: out/uefi-m1/working-tree.patch SHA-256 c8785b84a91526a4d2bb49f3a560bedbcd48f5b29f8c4c0fc517b22a94c86e6d and build1/overlay-manifest.json SHA-256 bba529ea387cb18fa7e1598e13de336e0357dfb2af1682c4b401e42e7450301a
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮会话用户授权“设备已经fastboot，授权启动”并提供屏幕 ID
artifact_sha256: 71f88d85c89e7dc763b5318b9ed4b95bf1dd5a983897d64fd6502e1e1d73184d
commands: capture-usb-console.py; fastboot boot recorder; fastboot boot reader; verify-fdt-replay.py usb.raw 0000000097B79E13 usb.fdt.txt
exit: 0
scope: 探针执行与完整帧回放通过，保留区审计实际为 INCOMPLETE
not_covered: 修正后的固件、动态内存分配、独立温复位按键确认、Linux EFI Stub、ExitBootServices、内核接管、fnOS、OTA
```
