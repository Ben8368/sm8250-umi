# Umi Recovery 只读原型构建试验

日期：2026-12-28
范围：本地工作树的 Linux 交叉编译与镜像封装。

范围为本地未提交工作树的 Linux 交叉编译和镜像封装。基线提交为
`6399bbc110728358ab45eae69933a7856c28c852`，实际输入为该基线叠加工作树修改的源码归档。
归档 SHA-256 为 `57622f8aa4d5de22af121ff72255a01a3245ab65a422cda489bab4c5b67249b6`。
本次使用本地已有的 6.18.68 CSOT 启动镜像生成载荷，未验证 c1193 安装环境。

Debian 12 x86_64 虚拟机使用 GCC 12.2.0、DTC 1.6.1、Python 3.11.2。
`efi-recovery` 编译链接、12 项 DTBO 预检、Boot v2 封装及摘要检查完成。
固件镜像 SHA-256 为 `1ee0e716cd630c039b3e40dfcca7f919fab59169cc8df55436c6fa7b3d7468eb`。
Recovery 载荷 SHA-256 为 `72d98795fe5cd4d720ac615d1527416ccfdb74f7d85fedda81f13c53ce3c452d`。

本地 `out/recovery-build-20261228/` 保留源码归档与构建证据包。证据包 SHA-256 为
`2209824c247ace924fe1053c82bb923d91a974c9974aee3603df7595264923ee`。
工作树未提交，不能把基线提交当成完整构建源码。真机交接、独立分区部署、ISO 安装和掉电恢复均未验收。
