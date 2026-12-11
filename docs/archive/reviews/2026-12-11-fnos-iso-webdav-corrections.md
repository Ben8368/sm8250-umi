日期：2026-12-11
范围：更正 fnOS ISO 盘点的来源归属与全量刷写记录的 WebUI 范围摘要。

# fnOS ISO 来源与 WebDAV 证据勘误

- ISO 素材盘点末段将安装介质与默认 donor 的区别归于 ISO 锁。该锁记录 ISO 的版本、摘要及只读检查，也记录了 `trimfs.tgz` 的摘要。介质用途见[官方 ARM ISO 静态审计](../../xiaomi-umi/uefi/official-arm-iso-audit.md)。默认原生路径使用已核验的官方 ARM64 归档，ISO 内的 `trimfs.tgz` 仅用于经用户明确要求的本地私有实验，见[来源规则](../../PROVENANCE.md#fnos-与厂商材料)与[来源锁说明](../../architecture/source-locks.md)。[原 ISO 素材盘点](../research/2026-12-09-fnos-uefi-iso-userland.md#可保留的草稿与后续适配入口)
- 全量刷写记录的开头摘要漏收了同一文档末尾的 WebUI 复验。2026-12-10 在 `d64d056` 上，用户报告点击开启时提示错误。刷新后 WebUI 显示已开启，`webdav.service` 处于 enabled/active，5005/5006 监听。弹窗的准确内容和原因仍待查，认证文件操作、HTTPS 客户端证书信任、FTPS 及配置存储后的 Docker 仍未验证。[WebUI 开启状态的 L3 记录](../../xiaomi-umi/evidence/fnos-uefi-iso-boot-20261209/README.md#2026-12-10-webdav-webui-开启状态复验)
