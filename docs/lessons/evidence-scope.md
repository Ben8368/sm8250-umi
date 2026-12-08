# 诊断成功不等于启动成功

适用：记录 EDK2/UEFI、RAM 探针或 CI 结果时。

- 现象：EFI 诊断应用在真机运行、`GetMemoryMap()` 成功，易被读成“UEFI 已启动 Linux”。USB 回放也出现过未取到完整帧的失败运行，与后来的成功记录并存。
- 原因：每个阶段的证据只覆盖所测环节：固件构建、EFI 应用、FDT 发布、GOP、内存图、Linux EFI Stub、`ExitBootServices()`、内核接管、发行版启动互不蕴含。
- 做法：
  1. 按阶段分别记录，未测阶段写“未验证”，不得推断。
  2. 失败运行与成功运行并列保留，成功不覆盖失败。
  3. QEMU、主机回归和编译成功单独标注环境，不记为真机；详见 [QUALITY](../QUALITY.md)。
  4. 历史包的验收不证明新构建，必须绑定准确源码、Linux SHA 与包摘要。
  5. 来源锁合入（OpenZFS / FFmpeg 补齐 `reviewed_tag` 与归档摘要并过 `checks`）只证明候选 tag 已审核锁定，不等于模块、镜像或媒体库已编译，也不等于真机可用；L2/L3 随常规打包或授权验收另记，见 [来源锁](../architecture/source-locks.md) 与 [CI](../CI.md)。
