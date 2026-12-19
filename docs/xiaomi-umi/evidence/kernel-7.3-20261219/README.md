# Linux Stable 7.3.y 迁移主机记录

日期：2026-12-19。范围：本地 CSOT lab、RX off、主机侧开发适配。基线为项目提交 `20ae9154f5bf4edec480b5692a791604db82a0d0` 加本轮未提交改动，Linux 为 [v7.3.9](https://github.com/gregkh/linux/tree/v7.3.9)（`d88db0afbbce4f1e9d73fcd16ec4ed872b6a5bc5`）。

## 适配与来源

- kernel.org 与 Stable 维护者镜像的在线选版均解析到同一正式标签及提交；实际 Git tag 剥离、检出的 HEAD 与 Makefile 版本一致。沿用锁定的 Android boot donor（SHA-256 `a7e4d341e35a663683bf41a8fe99d472bc6b8568aa1b54b05901dc7e9f2d842a`）。
- 7.3 lab 的 Armbian 清单逐项保留原始补丁摘要及范围判断。PM8150B 板级节点、必要 SoC DTS、TDM 和 haptics 继续保留。DSI REFGEN、MDSS reset 已可反向证明存在。FastRPC 的 ADSP 使用 7.3 上游单独的 heap，CDSP/SDSP 继续使用下游共享 heap。
- 上游 UFS AH8 和调度修复原有补丁因上下文变化不能直接反向应用，使用基于 7.3.9 的等价上下文确认。CSOT UBWC fallback 适配新的 match-data API，保留上游 SMEM bank-bit override。ADC5、PD PHY、TCPM 与 GENI NACK 的设备适配以独立补丁保留，原导入快照未改。
- 7.3 thermal cooling 注册的第二参数由 DT 节点改为控制器设备 ID。SMB5 和 PPS 各注册 ID 0；上游仍接受原有两单元 cooling map。编译告警暴露此接口差异，修复后两个原生对象以 `-Werror=int-conversion` 编译通过。
- 7.3 Btrfs 使用原生校验库（XXHASH、CRYPTO_LIB_BLAKE2B、CRYPTO_LIB_SHA256）。OpenZFS 锁仍为 2.4.5，其 [META](https://github.com/openzfs/zfs/blob/zfs-2.4.5/META) 声明 Linux 最大版本 7.3，模块未编译。

## fnOS 兼容性审计

对原始、干净的 7.3.9 源码，用 Git 对锁定 TRIM 110 个补丁逐一检查正向及反向应用。结果为反向通过 4 个、正向通过 25 个、两者均失败 81 个。独立检查没有加载前序补丁，因此后两类不能推断完整系列的应用结果。从 [TRIM 来源](https://github.com/CharlesGool/fnOS-cust-kernel/tree/6e24d88179117e46c78ce3023b793f3f2b93b444) 核对的 main 仍指向项目已锁定提交。

7.0.9 Btrfs 整体回移植及 6.18 ABI 桥（0043–0046、0050、0103、0105）必须按 7.3 原生实现逐项复核；0047 TRIM ACL、0048 unused hint、0049 quota 事务、0055 recvfile，以及 TRIMAFS 和 MD 私有 ABI 需继续移植并验证。原生 build 使用 6.18.y，7.3.y 原生入口在兼容栈移植完成前拒绝构建。

## 实际验证

Debian 12 x86-64 QEMU 虚拟机构建，GCC 12.2.0、GNU ld 2.40、GNU make 4.3、DTC 1.6.1、pahole 1.24。此记录为未提交开发树的主机结果，正式 L2 与真机 L3 尚未取得。

| 环节 | 结果与边界 |
| --- | --- |
| 自动选源及离线 pin | 实际在线 query 得到 7.3.9；16 项本地选源、清单回归通过 |
| 仓库检查 | 文档治理、库完整性检查通过；Linux 主机 CI 检查使用已有 Python 3.11.14 兼容模块后通过 |
| 补丁展开及有线充电 | 7.3.9 累积应用成功；CSOT、PD PHY RX、PPS、固定 PD、充电主机回归通过 |
| DTB | lab 和独立原生硬件审计均完成编译、verify-dtb 与 ABL DTB 生成；原生扁平 donor DTS 编译有数值 phandle 警告 |
| 相关内核对象 | TCPM、PD PHY、ADC5、GENI I2C、UBWC、DRM MSM、CSOT panel、Umi wired supply、SM8250 audio 交叉编译通过 |
| 原生 DRP 与存储硬件 | 7.3 专用 TCPM 源码通过固定/PPS profile、AVS 隔离与 source PDO 一致性主机测试。独立原生硬件树的 PD PHY、UFS、exFAT、DPU 和 wired supply 对象交叉编译通过，未加载 TRIM 栈 |
| 完整 Image 与 modules | 7.3.9-csot-lab 完整 Kbuild 退出码 0；thermal API 修正后重新链接 Image 和 622 个模块，全部模块 vermagic 为该内核版本。内置 Btrfs 检查与 boot 文件摘要通过。BTF 报告一条上游 BPF LSM 重名 ID 警告 |
| L3、fnOS 用户态、OTA | NOT RUN |

开发构建日志、选源记录、配置、暂存源码 SHA-256 清单、独立 TRIM 审计、Image 与 DTB 证据归档在本地主机 Git 忽略的 out/linux-7.3/evidence/retained-5。前四次构建分别暴露 PD PHY 补丁基线、GENI NACK、已上游化的 fbdev 标记和 RX host harness 失配，第五次源文件暂存与配置成功，Btrfs 旧校验 Kconfig 检查经修正后手工继续 Kbuild。修正 thermal API 后独立重新暂存的 SHA-256 清单与完成编译的源码清单逐字节一致。

| 记录 | SHA-256 |
| --- | --- |
| 7.3.9 初次暂存源码清单（修复 thermal API 前） | `a3aa7e4dd083bd7a10fac68749ef8b49f6391804ef465dee985a0a7357d712ce` |
| 7.3.9 修复 thermal API 后暂存源码清单 | `ea4f1a7f410404bf38c80229a851903c97d94f52ad35fd01120f3736d7262c82` |
| Lab Image | `9cdceb1cbec33c3e1c31c468a511bff91e4863219efbcb918c91ed8a2d036e60` |
| Lab 原始模块归档 | `e4b8aa72fcf6181248f84a665e8a1a83d1300235e67758ee12b0b9f75d94a212` |
| 平台补丁清单 | `8fda25c01afe5846345bf1ff5591e6c9970fddad511c9cc9d34269c7850fb8cd` |
| 有效 Kconfig | `d521e2ffa3b20c8737e430c14e597216c7ece80cf18e869f3b3389bd4dd4fb5a` |
| 原生 CSOT lab DTB | `77c1d5c0f90c861b45e72ef266f8c010ee2e767fb4d0727bb926da863499a898` |
| ABL DTB | `9a860f9066c8316fa5b4a8a476a2f848c749f2af441a6795aaaba7013c64891f` |
| 原生硬件审计的 ABL DTB | `beeede2131d52dfd2f6085c7a93f3d33203e2423ed1aee52d8205bcedf32c308` |
| 原生硬件审计的暂存源码清单（thermal 修复后） | `ba9448f6d6fc8687e92e64bef5a3038685d01676a2dc3b705742628cad52723a` |
| TRIM 独立审计 JSON | `3ec77bef873f44df26a65abdc5d4e82ad2c81031b760074f12760628a6af99b4` |
