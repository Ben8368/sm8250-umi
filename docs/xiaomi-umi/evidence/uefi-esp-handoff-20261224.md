# Umi 物理 ESP 临时固件与 UFS 停机检查

日期：2026-12-24。范围：WP-12 的主机实编、封装回读和启动器故障注入。

[此前的真机 GPT 试验](uefi-ufs-bank73-20261224.md)从 RAM 读取 Linux。
本次给固件卷里的物理 ESP 启动器配套空白 RAM FAT，按测试分区 UUID
`12345678-1234-5678-9abc-123456789abc` 另建文件型 GPT 夹具。
主备 GPT 和 FAT 回读通过。Umi ESP 根目录仅有 `LINUX.EFI` 和 `INITRD.GZ`，
RAM FAT 根目录为空。夹具使用 512 字节逻辑扇区，不能用作手机分区写入物料。

启动器在内核和 initramfs 就绪、发布 FDT 后调用 UFS 停机接口。
主机用模拟服务执行 16 个场景，包括停机成功后启动一次、超时阻止启动并清理资源、
FDT 发布失败时跳过交接。物理路径由固件构建覆盖，回调使用模拟服务。
此次保留上下文库参数未设置，未建立平台独占依据。

另用 QEMU 8.2.2 virt、Ubuntu AArch64 EDK2、只读 virtio-blk 和独立的
`--virt` GPT 文件运行。串口记录 `EFI_RAM2 StartImage` 和
`EFI_RAM2 LoadFile2 delivered 11962883 bytes`。超时 45 秒结束观察，
判据限于交付日志。QEMU 未执行 Umi UFS 适配器，未验证后续内核与用户态。

本地 `out/uefi-esp-handoff/` 保留构建日志、源码差异、封装脚本、串口日志与镜像。
下表第一项与基线提交共同标识本轮源码，覆盖固件、封装器与测试。

| 物料 | SHA-256 |
| --- | --- |
| source.patch | `13147d70e4c10b2a4d83732afccd3d8b13acee78b07ff0436f848ed0a18ba7b4` |
| fnOS boot 输入 | `d1df9fe38df72d520b716525a20fa5a0c715740a6c53b7535ee133894853f6b2` |
| overlay-manifest.json | `9fba005bcd8b899c1c6bc2ee6d9b6dfa71be51835e491d5bd0d586d39357354b` |
| Umi FD | `63a9c294870ce03f21c7f071371f04811dc46f7df65876323c5dd33718518753` |
| Umi GPT 夹具 | `e2c31c3f7f7f13c8f6adea2ae02d389c563c46afb87aaea54de6e7c5feb80165` |
| Umi RAM 临时封装 | `99085f8fedf42bbaed13498eff493cf80abc8d6ad9f26808ce8a2e44fe04e1cb` |
| QEMU GPT 夹具 | `92bf99701f0971b94a4a09f8d5a9c9b4a2fb6d1c87ea6552bd6ed1eece623682` |
| QEMU 固件 | `d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43` |
| QEMU 串口 | `53870784d0be9ba81128484cfc5e4afb2965f5385430e86f53b98173554261ee` |

```umi-evidence
level: L2
claim: Umi 物理 ESP 固件编译、空 RAM 包装回读与文件型 ESP 封装通过主机验证
result: PASS
date: 2026-12-24
environment: Ubuntu 24.04 WSL2 x86_64
origin: local
repository: Ben8368/sm8250-umi
branch: codex/umi-physical-esp-handoff
source_sha: aa550d1802ccb1b7ee5c3e7fb87cac6f5cc32182
firmware_sha: 48bc41218c480519bfd299c22205f44e418df9d0
profile: umiLinux DEBUG CLANGPDB AARCH64
toolchain: clang 18.1.3、LLD 18.1.3、dosfstools 4.2、mtools 4.0.43
config: 基线加上表源码补丁。原生 fnOS、运行时复位、只读 UFS 接管、测试 ESP 分区 UUID，未指定上下文库。
artifact_sha256: 99085f8fedf42bbaed13498eff493cf80abc8d6ad9f26808ce8a2e44fe04e1cb
commands: tools/build/uefi.sh、sha256sum -c SHA256SUMS、package-fnos-esp.py、sgdisk -v、package-linux-efi.py 及 --verify-only
exit: 0
scope: 固件及应用编译、产物摘要、GPT 与 FAT 文件回读、Android RAM 封装与空 FAT 复核
not_covered: 物理 UFS ESP、真机 DMA 与路由恢复、fnOS 真机启动、持久安装和 OTA
```
