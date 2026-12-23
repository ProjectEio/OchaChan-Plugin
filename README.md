# OchanChan-Plugin

这里分发 [Ocha Chan](https://github.com/ProjectEio/OchaChan) 的 Android ARM64 引擎插件。插件源码、构建脚本和 [SDK](https://github.com/ProjectEio/OchaChan/tree/main/sdk) 在主仓维护。

## 安装插件

1. 从 [主仓发布页](https://github.com/ProjectEio/OchaChan/releases) 安装适用于 Android 14 及以上 ARM64 设备的 `Ocha.apk`。
2. 在 [插件发布页](https://github.com/ProjectEio/OchanChan-Plugin/releases) 选择与宿主相同的版本标签，查看 `plugins.csv` 中的功能和文件特征。首次发布前，这里没有可下载的插件。
3. 下载需要的单个插件 ZIP，保持压缩状态，在 Ocha Chan 内导入。可用该版本的 `SHA256SUMS.txt` 校验文件。

插件不含游戏数据。部分插件仅支持识别、索引、网页导出或媒体播放，详见 `remaining.csv`。

## 维护者操作

主仓的 demo 版本公开后，在 [Import demo plugins](https://github.com/ProjectEio/OchanChan-Plugin/actions/workflows/import.yml) 选择 **Run workflow**，输入主仓的完整标签，例如 `v0.3.0-demo.1`。

默认只验证插件合集、逐包摘要和 CSV 清单。勾选 **Create a draft prerelease** 才会生成同标签的预发布草稿。审核附件后，在 Releases 页面手动发布。工作流只读取主仓公开的附件，使用本仓的临时令牌写入草稿。
