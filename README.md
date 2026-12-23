# Ocha Chan 插件商店

[浏览最新插件索引](https://github.com/ProjectEio/OchanChan-Plugin/releases/latest) · [提交或更新插件](https://github.com/ProjectEio/OchanChan-Plugin/issues/new?template=plugin.yml) · [申请开发者证书](https://github.com/ProjectEio/OchanChan-Plugin/issues/new?template=certificate.yml) · [官方插件源码和发行包](https://github.com/ProjectEio/OchaChan-Builtin-Plugins)

本仓保存发行清单、证书状态、投稿模板和校验工作流。插件源码与二进制发行包由开发者在自己的仓库维护。用户可在 [Ocha Chan](https://github.com/ProjectEio/OchaChan) 的插件商店中安装或更新，也可下载单个 `.ocha` 导入。旧版 1.0.0 使用的原始附件继续保留。

## 上架与更新

1. 依照[签名规范](https://github.com/ProjectEio/OchaChan/blob/main/sdk/signing.md)生成开发者密钥并申请二级证书。仅提交公钥。
2. 在自己的仓库创建公开 Release，上传已签名的 `.ocha`。使用标准 ZIP 时同时上传 `.zip` 和 `.zip.sig`。版本须与 `ocha.ini` 中的三段式版本一致。更新已有插件时递增版本，保留旧版文件。
3. 填写[上架 Issue](https://github.com/ProjectEio/OchanChan-Plugin/issues/new?template=plugin.yml)，保留标题前缀 `[上架]`。或提 PR，只添加或修改 `releases/<插件 ID>.json`。

```json
{
  "id": "example",
  "version": "1.2.3",
  "url": "https://github.com/owner/project/releases/download/v1.2.3/example.ocha"
}
```

`url` 必须直达 GitHub、Gitee 或 Codeberg 的公开 Release 附件，以 `.ocha` 或 `.zip` 结尾。标准 ZIP 的签名材料从 `<url>.sig` 获取，客户端无需单独下载签名。请勿使用短链接、临时下载地址或包含访问凭据的 URL。`official` 用于官方插件整批发版。

CI 只读取提交的清单，独立下载附件，核对根签名、二级证书、吊销状态、ID、类别、版本、ABI 和 ZIP 中的文件摘要。通过后会合并对应 PR 并发布目录。Issue 投稿校验通过后直接写入清单。失败时请在 [Actions](https://github.com/ProjectEio/OchanChan-Plugin/actions) 查看详情，修正后编辑 Issue 或更新 PR。

## 客户端清单

- [manifest.json](https://github.com/ProjectEio/OchanChan-Plugin/releases/latest/download/manifest.json) 记录版本、下载直链、原始 `ocha.ini`、开发者证书和签名。每次上架生成新索引 Release，正文展示插件目录，附件仅有清单和目录。新版客户端为 GitHub 上的索引和插件包自动选择线路，按内置公钥校验每条记录和安装包。1.0.0 的商店仍使用初始目录。
- [channel.json](channel.json) 由根密钥签署，提供应用版本和证书吊销记录。其初始插件列表供旧客户端使用。
- [root.pub](root.pub) 供核对，信任锚为宿主内置公钥。证书吊销及清单续签见[维护说明](https://github.com/ProjectEio/OchaChan/blob/main/tools/RELEASE.md)。
