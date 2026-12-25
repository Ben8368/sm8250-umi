# U-Boot UFS PHY regulator 故障注入

2026-12-25，在 Xiaomi Mi 10 CSOT 上用临时 efi-lab 镜像执行 RAM 启动。
镜像只在 `out/` 中加入测试改动，没有写入 Boot 或其他设备分区。测试结束后
执行 U-Boot `reset`，原生 fnOS 恢复启动；SSH 可用，根卷为 `/dev/sda34`
Btrfs，SSH 服务为 active。

## 注入与结果

临时改动只存在于本地构建源码：读取首路 regulator 的实际状态后，保留原始
状态日志并临时强制测试分支申请一次 enable vote；第二路 regulator 完成状态
读取后注入 `-EIO`。该错误触发 `qmp_ufs_probe()` 的 `err_vregs` 路径。

真机串口记录显示：首路 `ldoa5` 的实际状态为 `enabled=1`，临时镜像成功把
它记入本次获取的 vote 账本；第二路 `ldoa9` 返回注入的 `-EIO`；清理路径
调用 `regulator_set_enable(ldoa5, false)` 并返回 0。随后 UFS probe 按预期
失败，未把这次预期失败当作 UFS 正常初始化通过。设备 reset 后重新启动 fnOS，
根 Btrfs 与 SSH 均可用。

这证明本次指定失败点会到达 regulator unwind，且 unwind 的 disable API 返回
成功。没有独立测量 PMIC 电压；这不覆盖其他 regulator、clock 或 PHY 失败点，
也不证明所有错误路径均有真机覆盖。

镜像 SHA-256：
`2bb915dfc17504f3f3e321dc71cc86dc64201c4b6e9d14d142dd05cb9a26e910`。
串口日志 SHA-256：
`52b2e871f5b2a5dbad2fbd5a1848edd85be462ad9f2cfba34ff1d6ad9439d3a3`。
镜像、原始串口日志、临时注入补丁和完整构建目录保存在本机 `out/` 与
WSL `/home/benluo/umi-uboot-fault-injection-20261225/`，均未纳入 Git。

```umi-evidence
level: L3
claim: Umi CSOT 真机中第二路 UFS PHY regulator 注入 -EIO 后，首路本次新增 vote 进入 unwind 并成功释放
result: PASS
date: 2026-12-25
environment: Xiaomi Mi 10 CSOT 实机，经 bootloader Fastboot RAM 启动并以 USB ACM 串口验收
origin: local
repository: Ben8368/sm8250-umi
branch: codex/ufs-regulator-rollback
source_sha: 997b27f03fb4ecb35e1a569563b302b8df968196
firmware_sha: 904d52b8cc8ae5e7983fc2a328a1fde200702c93
profile: efi-lab，临时 regulator 故障注入
toolchain: aarch64-linux-gnu-gcc 13.3.0、GNU ld 2.42
config: umi.config.resolved SHA-256 9e4d9e4a25a1ed54d9391be7ff87115a5e937f5be1111529d1ad395d093c6745
device: Xiaomi Mi 10 Umi
variant: CSOT
authorization: 本轮用户要求验证设备故障注入；此前明确授权重启到 Fastboot 并验收
artifact_sha256: 2bb915dfc17504f3f3e321dc71cc86dc64201c4b6e9d14d142dd05cb9a26e910
commands: fastboot boot 临时镜像；U-Boot 串口执行 ufs init、reset；SSH 检查 findmnt -no SOURCE,FSTYPE / 与 systemctl is-active ssh
exit: NOT APPLICABLE: ufs init 因预期注入 -EIO 而失败；PASS 判据是串口确认 unwind disable_ret=0，随后 fnOS 根 Btrfs 与 SSH 恢复
scope: ldoa5 实际 enabled=1；注入测试请求记录 acquired_vote=1；ldoa9 注入 -EIO；ldoa5 unwind API 返回 0；reset 后 fnOS 根卷和 SSH 可用
not_covered: PMIC 实际电压测量、其他错误路径、正常 EFI/Linux 交接、冷启动、Boot 分区刷写
```
