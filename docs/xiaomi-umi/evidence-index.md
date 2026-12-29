# Umi 外部证据索引

归档编号与本机目录无关。仅公开摘要和复核范围，不分发设备日志、用户信息和私有镜像。历史记录按[归档索引](../archive/README.md)原样保存，可能含本机路径，不宜直接转发。

## UMI-OTA-20261202

fnOS 1.1.31 至 1.2.1202 的[原始清单](evidence/ota-20261202/README.md)用相对文件名定位独立归档中的五个文件。2026-12-29 重新计算本地原件的 SHA-256，前四份日志与原记录逐项一致。

第五项“真机跟进.md”的历史摘要为 65 个十六进制字符，格式无效。本次读到的文件摘要为
`60774a5f2bfd13a0b55b6daad1390321effc6f2563fd76bc5f790d36bc619be8`。
该值仅标识现存副本，无法据此确认与当时的文件逐字节一致。其余归档内容未复核。

## UMI-ISO-1011

官方 ARM64 1.2.1011 安装介质的静态审计收录于 2026-12-07，发行版元数据标识 Debian 13。公开复核可使用[来源锁说明](../architecture/source-locks.md)和[安装内核勘误](evidence/uboot-official-iso-20261228.md)。后者核对了 GRUB 实际加载的 c920 与 initramfs，仅在 QEMU 启动，不包含 Umi 真机安装结果。

## UMI-RELIABILITY-20261229

[非空卷重装、挂起与更新记录](evidence/umi-reliability-20261229.md)的 `source_sha` 绑定 `626169a3d99e2dbaf37805f30ef04a2b912d535c`。首轮 `build.sh` 和 `umi-slot.c` 与该提交不同，按下表摘要识别。下列 SHA-256 供原件持有人复核。清单记录相对路径和逐文件摘要，排除文档。

| 原件 | SHA-256 |
| --- | --- |
| 首轮菜单及第二版共用的 efi-recovery.env | `feaaab74274b5c3ebfbb25f0b969a983c1f225cac0cab92baaffe58025626ed4` |
| 两版共用的 umi-menu.c | `53ecc8d41535f1c7ad0b6dc3101e60c747f57c6af14f53cdffc65655a1763726` |
| 首轮 build.sh | `6dcdbb4be6385c3868e7d7e3fa8af4fa7a28c46cc17910fa68cb44725bd2b949` |
| 首轮 umi-slot.c | `9b6570055aa840958c4fe7d52579b02b98bef61ec43b79d7868c03e28ce53f3d` |
| 安装及重启 actions.log | `635f264d853ebd8c4864b499d89ced3277ff3ea5442efcacea11272f6e719b05` |
| 重装前后 before.json、after.json 和 OTA 前 proof-baseline.log | `0e33228b4d56a103bad1adb2aad7f6ca043cd3e1d93e74765090b01a8a220cb2` |
| 第二版挂起测试 source.json | `cddca02f258b52f40e8a6a70e68a203ce53d73ac811a430fad2b3bd728555c62` |
| 设备模块和源码核对 verify-guard.log | `3a752d8f8ebd35c2f1dba920c8b9e0e8f1f1d4adac77b23e790065c0c487cd7f` |
| 复测注入 hang-repeat.sh | `f80d11601afcc25b93e461aaf4dd750f529418a57b8a8a97d8a6188814dc4cdc` |
| 复测管理恢复及候选标记 timing.log | `190862b0d5b6f34f20dcdd9cf42da772ef09c6bcb5eb8809a4fd1db22d67dc89` |
| 更新时 source-ota.json，增加探测后超时检查 | `66b51b1d6948d31886a72dfb970fa4e0070aa3f9895a63db4450530461732963` |
| 临时挂载脚本 volume-ota.sh | `1ce35976483354de5335cf27be764bc2327c00828e03c4a3b6d813c989dc210c` |
| 更新前 ota-baseline.log | `9c92127b40e77f724679bbf0b3327fff2294399b0a5c50dc82c0250b0583d420` |
| OTA 入队记录 queued.log | `6c5d07958cbf631b819b44d78fc763f1993478bd2489c91f0ef05c9bff07bd42` |
| 状态变化 ota.log | `60decdfe35d102ed3905c2b1be19ffad22a1008c0b86ebabdcaf0886659a5d5b` |
| 首次自动重启后 validated.log | `63663b0080a341934574f958e6f8317c1dfd89d5892d1ca074fe4f624522d2f1` |
| 升级后 proof-upgraded.log | `0e33228b4d56a103bad1adb2aad7f6ca043cd3e1d93e74765090b01a8a220cb2` |
| 恢复默认缓存后启动 native-stable.log | `dd49f59b278ca4cba59115a1282c62f982303032e7470ae6549e3c0d29a1a47b` |
| 系统服务及文件复核 last-check.log | `1875a6e4fbdc9989fca314101396ca044731aa7c15d6910463d66e82014cb33b` |
| 再重启后 proof-persist.log | `0e33228b4d56a103bad1adb2aad7f6ca043cd3e1d93e74765090b01a8a220cb2` |
| 存储空间状态 storage-persist.log | `c7c36a806655fc809f089492c4be65c937e8a4dbdf26f3e97923e237e9200c58` |
