# Ocha Chan 插件商店

- [插件索引](https://github.com/ProjectEio/OchanChan-Plugin/releases/latest)
- [上架/更新插件](https://github.com/ProjectEio/OchanChan-Plugin/issues/new?template=plugin.yml)
- [申请开发者证书](https://github.com/ProjectEio/OchanChan-Plugin/issues/new?template=certificate.yml)
- [官方插件](https://github.com/ProjectEio/OchaChan-Builtin-Plugins)

## 上架与更新

1. 在公开 Release 上传已签名的 `.ocha`（或 `.zip` + `.zip.sig`），版本须与 `ocha.ini` 一致，更新时递增版本。
2. 提交[上架 Issue](https://github.com/ProjectEio/OchanChan-Plugin/issues/new?template=plugin.yml)（标题保留 `[上架]`），或 PR 仅新增/修改 `releases/<插件 ID>.json`：

```json
{
  "id": "example",
  "version": "1.2.3",
  "url": "https://github.com/owner/project/releases/download/v1.2.3/example.ocha"
}
```

`url` 须为 GitHub、Gitee 或 Codeberg 的公开 Release 附件直链（`.ocha` 或 `.zip`）。

## 索引与校验

- `manifest.json`：随每次上架 Release 发布，供客户端获取插件清单、证书与下载直链。
- `channel.json`：根密钥签署的应用版本与证书吊销列表。
- `root.pub`：根公钥。
