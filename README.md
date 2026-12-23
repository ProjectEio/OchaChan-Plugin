# OchanChan-Plugin

[Ocha Chan](https://github.com/ProjectEio/OchaChan) 的签名插件商店。1.0.0 提供 **101 个引擎插件**，覆盖的格式、支持范围和独立下载链接见[插件目录](PLUGINS.md)。功能插件用于文字处理及会话扩展，首版没有内置功能插件。

## 安装

在 Ocha Chan 的「插件 → 插件商店」中搜索并安装，或从 [Releases](https://github.com/ProjectEio/OchanChan-Plugin/releases/latest) 下载单个 `.ocha` 后直接导入。兼容 Android 14 及以上 ARM64 设备，插件 ABI 为 8。部分插件仅支持检测、媒体播放或部分游戏场景。插件不包含游戏本体。

应用内置根公钥，并在每次启动时读取本仓的 [channel.json](channel.json)。它包含应用更新、吊销记录和插件目录的签名数据。安装前核对二级证书、授权 ID、类别和完整性，启动时复核已安装文件。即使开启开发者模式，商店下载仍然验签。

## 开发者

1. 参阅[开发者签名规范](https://github.com/ProjectEio/OchaChan/blob/main/sdk/signing.md)，在本地生成自己的密钥对。
2. [申请开发者证书](https://github.com/ProjectEio/OchanChan-Plugin/issues/new?template=certificate.yml)，只提交公钥和项目资料，不得上传私钥。
3. 使用获批证书签署 `.ocha` 后提交发行文件和源码以供审核。申请吊销时提供证书序列号及原因。

[维护者发布与吊销流程](https://github.com/ProjectEio/OchaChan/blob/main/tools/RELEASE.md)
