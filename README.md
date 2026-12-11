# MoviePilot-Plugins（个人聚合插件库）

参考 [MoviePilot 官方插件市场](https://github.com/jxxghp/MoviePilot-Plugins) 的目录结构维护的个人插件仓库，
聚合多个上游插件，做 V3 适配与本地增强。插件开发与目录约定见 [食用说明](MP-README.md)。

## 插件市场添加

在 MoviePilot「插件 → 插件市场」中填入本仓库地址即可安装：

```
https://github.com/xheia/MoviePilot-Plugins
```

## 插件列表与上游引用

| 插件 | 目录 | 版本 | 上游来源 | 说明 |
| --- | --- | --- | --- | --- |
| 歌单同步与订阅 MusicSubscribe | `plugins.v3/musicsubscribe` | 2.7.1 | [baozaodetudou/MoviePilot-Plugins](https://github.com/baozaodetudou/MoviePilot-Plugins)（逗猫）v7.2 | 同步 QQ/网易云/Spotify 歌单到 Plex/Emby，缺失曲目订阅，见 [插件 README](plugins.v3/musicsubscribe/README.md) |
| 自动订阅助手 AutomaticSubscriptionAssistant | `plugins.v3/automaticsubscriptionassistant` | 3.1.0 | [Aqr-K/MoviePilot-Plugins](https://github.com/Aqr-K/MoviePilot-Plugins) 3.1.0 | 五源聚合 + 组合过滤 + 订阅管理，见 [插件 README](plugins.v3/automaticsubscriptionassistant/README.md) |
| 媒体库服务器刷新 V3 MediaServerRefresh | `plugins.v3/mediaserverrefresh` | 2.0.0 | [jxxghp/MoviePilot-Plugins](https://github.com/jxxghp/MoviePilot-Plugins) V1 1.2 / V2 1.3.3 | V3 专用实现；按代际跃迁为 2.0.0 避免被官方 V2 1.3.3 遮蔽，Plex 改走 HTTP API，见 [插件 README](plugins.v3/mediaserverrefresh/README.md) |

> 各插件目录内的 `README.md` 与 `package.v3.json` 中的 `upstream` 字段记录了上游仓库、
> 基线版本与本地改动，供后续与上游同步时比对。

## 目录结构

- `plugins.v3/`：MoviePilot V3 专用插件（要求 MoviePilot >= 3.0.0）
- `tests/v3/`：对应插件的测试
- `package.v3.json`：V3 插件市场索引（`version` 与插件类 `plugin_version` 必须一致）
- `icons/`：插件图标

开发与发布约定见 [MP-README.md](MP-README.md)。
