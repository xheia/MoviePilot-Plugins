# MoviePilot 第三方插件库开发说明（V3）

本仓库是个人维护的 **MoviePilot V3 插件仓库**，目录与元数据按官方规范组织：
- 官方插件主仓：<https://github.com/jxxghp/MoviePilot-Plugins>
- 官方 V3 开发指南：<https://github.com/jxxghp/MoviePilot-Plugins/blob/main/docs/Plugin_Development.md>
- 官方仓库与发布指南：<https://github.com/jxxghp/MoviePilot-Plugins/blob/main/docs/Repository_Guide.md>

> 不要开发用于破解 MoviePilot 用户认证、色情、赌博等违法违规内容的插件。

## 1. 仓库结构（V3）

```text
MoviePilot-Plugins/
├── plugins.v3/<plugin_id_lower>/   # V3 插件源码，一个插件一个目录
│   ├── __init__.py                 # 插件主类定义在此，目录名 = 类名小写
│   ├── pyproject.toml              # V3 第三方依赖清单（可选）
│   ├── README.md                   # 插件说明（推荐）
│   └── frontend/dist/assets/       # Vue 联邦构建产物（Vue 插件需要）
├── tests/v3/<plugin_id_lower>/     # 测试放在源码目录之外
├── package.v3.json                 # V3 插件市场索引（本仓库唯一索引）
├── icons/                          # 图标
└── README.md / MP-README.md        # 仓库说明
```

关键约定：
- 插件主类 `XxxPlugin` 对应索引键 `XxxPlugin`，目录名必须为其小写 `xxxplugin`。
- 市场元数据写在 `package.v3.json`，其中 `version` 必须与插件类的 `plugin_version` 一致，`history` 顶部必须是当前版本。
- 同名插件若官方旧代索引版本更高，市场会按“最高版本”合并，因此 V3 专用实现必须按官方规则做代际跃迁：`x.y.z -> (x+1).0.0`。
- Vue 联邦插件必须设置 `"release": true`，否则不会进入正式 Release 打包；构建产物中不得包含 `__federation_shared_vuetify/styles-*.css`，也不要把 Vuetify/MDI 全局样式带入宿主页面。

## 2. 在 MoviePilot 中添加本仓库

在 MoviePilot「插件 → 插件市场」中填入：

```text
https://github.com/xheia/MoviePilot-Plugins
```

插件索引读取的是 `https://raw.githubusercontent.com/xheia/MoviePilot-Plugins/main/package.v3.json`，
成功读取后缓存 30 分钟；刚发布看不到更新时可在插件市场点“刷新”，或等待缓存过期（失败索引缓存 5 分钟）。

## 3. 图标

- `package.v3.json` 的 `icon` 与插件类中的 `plugin_icon` 建议保持一致；本仓库统一使用完整 HTTP URL：
  `https://raw.githubusercontent.com/xheia/MoviePilot-Plugins/main/icons/<文件名>`。
- 图标放在仓库根目录 `icons/`。

## 4. 依赖

V3 插件的额外 Python 依赖写在插件目录的 `pyproject.toml`：

```toml
[project]
name = "moviepilot-plugin-myplugin"
dynamic = ["version"]
requires-python = ">=3.14"
dependencies = []
```

不要提交 `uv.lock`，不要在插件代码里直接执行 pip / uv。依赖安装到宿主共享环境，禁止降级或覆盖核心依赖。
本仓库插件目前均不声明额外依赖（宿主已提供 apscheduler、beautifulsoup4、pytz 及 HTTP / 浏览器能力）。

## 5. 配置与页面

- 后端能力优先从 `app.sdk.*` 获取；不要新增对宿主内部目录的无必要依赖。
- 插件运行数据写入 `get_data_path()`，不要写回源码目录。
- 配置页 / 详情页优先 Vuetify JSON；复杂交互使用 Vue 联邦模式（`get_render_mode()` 返回 `"vue", "<产物目录>"`）。
- Vue 联邦插件前端构建时须过滤 `node_modules/vuetify` 与 `node_modules/@mdi` 的样式，避免污染主程序。

## 6. 发布前自检

```bash
python -m compileall plugins.v3
python <官方仓库>/.github/scripts/check_plugin_versions.py package.v3.json
python <官方仓库>/.github/scripts/check_federation_css.py --root .
git diff --check
```

版本三处必须一致：插件类 `plugin_version`、`package.v3.json` 的 `version`、`history` 顶部版本。
