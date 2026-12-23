## 上架或更新插件

只添加或修改一个 `releases/<插件 ID>.json`。插件源码及签名包请放在开发者自己的仓库。

```json
{
  "id": "example",
  "version": "1.2.3",
  "release": "https://github.com/owner/repo/releases/tag/v1.2.3"
}
```

- [ ] 已用获批的开发者证书签署 `<插件 ID>.ocha` 并公开发布。
- [ ] 版本与签名包一致，更新时已递增版本。
- [ ] 没有提交密钥、二进制、源码或自动生成的目录文件。
