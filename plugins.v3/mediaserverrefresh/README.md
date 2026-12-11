# 媒体库服务器刷新 V3（Plex HTTP API 版）

MoviePilot V3 专用插件。整理完成后自动刷新 Emby / Jellyfin / Plex 的海报墙，
由 [jxxghp/MoviePilot-Plugins 的「媒体库服务器刷新」](https://github.com/jxxghp/MoviePilot-Plugins/tree/main/plugins/mediaserverrefresh)
移植而来。

## 为什么单独做 V3 版本

- 上游插件只有旧版与 V2 版，V3 插件市场索引没有对应条目。
- Plex 从 1.28.1 起把 `Plex Media Scanner --scan` / `--refresh` 标记为废弃，
  调用时服务端会反复打印：

  ```text
  The '--scan' operation is deprecated and will be removed in future versions of Plex Media Server.
  The '--refresh' operation is deprecated and will be removed in future versions of Plex Media Server.
  ```

- 本插件的 Plex 分支只使用媒体服务器 HTTP API：

  ```text
  GET /library/sections/{sectionKey}/refresh?path=<URL 编码后的目录>
  GET /library/sections/all/refresh
  ```

  通过 plexapi 的 `PlexServer.query()` 发出，不启动 Scanner 命令行，
  也不调用任何带 `--scan` / `--refresh` 参数的外部进程。

## 安装与升级

在 MoviePilot「插件 → 插件市场」中确认已添加本仓库：

```text
https://github.com/xheia/MoviePilot-Plugins
```

同步源后安装/更新「媒体库服务器刷新 V3」。要求 MoviePilot >= 3.0.0。

> 与官方插件同名但不同标识：本插件 Market Key 为 `MediaServerRefresh`、
> 显示名为「媒体库服务器刷新 V3」，目录为 `plugins.v3/mediaserverrefresh`。
> 旧版插件配置不会自动迁移，请在本插件中重新选择媒体服务器。

## 配置项

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| 启用插件 | 关 | 宿主右上角开关同样生效 |
| 媒体服务器 | 空（全部） | 从已启用的媒体服务器实例中选择；不选则刷新全部 |
| 延迟时间（秒） | 0 | 同一窗口内的多个整理事件合并成一次刷新 |
| 同一目录冷却时间（秒） | 0 | 同一服务器 + 同一目录在该时间内只刷新一次，用于抑制重复扫描日志 |
| Plex 刷新方式 | 按路径局部刷新（HTTP API，推荐） | 可选：按路径局部刷新 / 整库刷新 / 使用宿主刷新接口 |

### Plex 刷新方式说明

- **按路径局部刷新（HTTP API，推荐）**：用 `PlexServer.library.sections()`
  读取媒体库目录，按整理目标路径匹配 section，再调用
  `/library/sections/{key}/refresh?path=...`。只扫描本次入库目录。
  目标路径找不到所属媒体库时降级为 `/library/sections/all/refresh`。
- **整库刷新（HTTP API）**：每次只请求 `/library/sections/all/refresh`，
  适合目录归属判断不准、希望简单粗暴的场景。
- **使用宿主刷新接口**：调用 MoviePilot V3 的
  `instance.refresh_library_by_items(items)`。V3 宿主内部同样走 HTTP API，
  可作为前两种方式的兼容回退。

无论哪种方式，插件都不会调用 `Plex Media Scanner.exe` / `Plex Media Scanner`
的 `--scan` / `--refresh` 动作。

Emby / Jellyfin 分支仍使用宿主提供的刷新接口：Emby 按项目局部刷新，
Jellyfin 因缺少单项目接口而刷新整库。

## 日志

正常运行时可以看到：

```text
Plex[Plex] HTTP API 刷新：3 - /media/movies/Movie%20(2024)
```

若仍看到 `--scan` / `--refresh` 的废弃告警，说明扫描请求来自其它插件
（如第三方 autoscan 类插件）或 Plex 自身的定时任务，请在 MoviePilot 插件列表中
排查其它触发源；本插件不会发起这类命令行调用。

## 上游对照

| 项目 | 上游 V1/V2 | 本插件 |
| --- | --- | --- |
| 目录 | `plugins/` / `plugins.v2/` | `plugins.v3/` |
| 宿主接口 | `app.modules.plex.Plex()` / `MediaServerHelper` | `app.sdk.services.MediaServerHelper` |
| 事件导入 | `app.core.event` | `app.sdk.events` |
| Plex 刷新 | 宿主 `refresh_library_by_items` | 直接 `PlexServer.query()` 走 HTTP API |
| 事件数据 | 仅 dict | dict + V3 结构化事件对象 |
| 目标路径 | 字符串 / Path | 统一归一为 `Path` |

## 版本

- v2.0.0：按官方 V3 代际跃迁规则从 v1.0.0 提升；官方 V2 索引同名插件为 1.3.3，低版本会被市场合并规则遮蔽。功能与 v1.0.0 相同。
- v1.0.0：V3 专用实现；Plex 刷新改为 HTTP API，新增刷新方式与同目录冷却配置。
