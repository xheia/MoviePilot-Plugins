"""歌单同步与订阅（MoviePilot V3）。

两件事同等重要：

1. **同步歌单** —— 把网易云 / QQ音乐 / Spotify 的歌单（以及网易云每日推荐）
   同步成 Plex / Emby 的音乐播放列表，库里已有的曲目不重复添加，
   并把播放列表的**总览**（摘要）写成来源、同步时间与曲目统计；
2. **缺失订阅** —— 同步时媒体库里搜不到的曲目汇总成待订阅清单，
   在数据页按歌曲 / 专辑粒度、按整张专辑或按整个来源歌单一键推送订阅，
   订阅前先确认识别结果是音乐来源、专辑曲目总数已知、宿主没有重复订阅。

网易云的登录与取数统一交给本地部署的 ncm-api 容器（``moefurina/ncm-api``），
插件不内置加密实现，也不做无人值守的自动订阅。

**性能约定**：一轮同步先把全部歌单拉成快照再分发给各媒体服务器；按服务器建
曲库索引，逐曲匹配不再请求媒体库；同步用非阻塞锁互斥；订阅走有界并行 +
失败退避，成功后即入宿主原生搜索队列。曲库匹配按「歌名 + 专辑」或
「歌名 + 歌手」命中即算。

**v2.6.0 起**：配置项收敛为「必填 3 项 + 高级设置」，三个歌单文本框合并成
一个自动识别平台的列表；下线酷狗 / 酷我 / 咪咕，修正 Spotify 凭据与分页；
新增一键自检、逐行格式校验、歌单测试读取；订阅支持粒度标注与整单订阅。

**v2.7.0 起**：新增 QQ 音乐「推荐歌单」——匿名直连官方 PlaylistSquare 接口
（无需登录、无需额外部署服务），把 N 个推荐歌单合并成固定播放列表「QQ推荐」，
每轮全量替换，避免推荐内容变化后在媒体服务器里堆积历史播放列表。

**v2.8.0 起**：配置页新增「推荐歌单勾选」——QQ 音乐（匿名）与网易云
（优先匿名 ``/personalized``，回退需登录的 ``/recommend/resource``）列出推荐歌单，
勾选后写成普通歌单行并立即触发一轮同步；旧的自动合并「QQ推荐」保持兼容。
"""

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from threading import Lock
from typing import Any, Callable, Dict, List, Optional, Tuple

import pytz
from apscheduler.triggers.cron import CronTrigger

from app.plugins import _PluginBase
from app.sdk.config import settings
from app.sdk.logging import logger
from app.sdk.services import ServiceConfigHelper

from .config import (
    CONFIG_PREFIX,
    DEFAULT_NCM_API_URL,
    DEFAULT_SUBSCRIBE_USER,
    defaults,
    is_example_api_url,
    normalize,
    parse_playlist_entry,
    parse_playlists,
    split_lines,
)
from .music.emby import EmbyMusic
from .music.index import LibraryIndex
from .music.netease import NeteaseClient, NeteaseError
from .music.plex import PlexMusic
from .music.platform import PlatformError, get_platform, list_platforms, platform_label
from .music.subscribe import (
    MUSIC_TYPES, TARGET_ALBUM, TARGET_SONG, MusicSubscriber,
)
from .music.track import Track, compact_text, format_duration
from .store import HistoryStore, PendingStore, pending_key

#: 插件数据键名：最近一次同步统计
SYNC_STATS_KEY = "sync_stats"
#: 插件数据键名：歌单快照（一轮一次，跨媒体服务器复用）
SNAPSHOT_KEY = "playlist_snapshot"
#: 订阅失败后的重试冷却（秒）
RETRY_COOLDOWN = 3600
#: 订阅历史保留天数（过期且不在宿主订阅列表才清理）
HISTORY_KEEP_DAYS = 90
#: QQ 音乐推荐歌单：N 个推荐歌单合并成这一个播放列表，每轮全量替换
QQ_RECOMMEND_PLAYLIST = "QQ推荐"
#: 快照键（必须稳定，接口失败时才能沿用上一轮的推荐结果）
QQ_RECOMMEND_LABEL = "QQ推荐歌单"


class PlaylistJob:
    """一次歌单同步任务。

    ``fetch()`` 返回 ``[(播放列表名, 曲目列表), ...]``：普通歌单只有一项，
    网易云「每日推荐歌单」这类一次会展开成多个播放列表。
    """

    def __init__(self, source: str, name: str, users: List[str],
                 fetch: Callable[[], List[Tuple[str, List[Track]]]], label: str = "",
                 error: str = "", replace: bool = False) -> None:
        self.source = source
        self.name = name
        self.users = users
        self.fetch = fetch
        self.label = label or name
        #: 配置行格式不规范时直接带着原因跳过
        self.error = error
        #: 全量替换：推送前删掉同名播放列表再重建（QQ 推荐歌单专用）
        self.replace = replace


class MusicSubscribe(_PluginBase):
    # 插件名称
    plugin_name = "歌单同步与订阅"
    # 插件描述
    plugin_desc = "把网易云 / QQ音乐 / Spotify 的歌单同步成 Plex / Emby 播放列表，并把媒体库里缺失的曲目汇总成清单，按歌曲、专辑或整单推送订阅。"
    # 插件图标
    plugin_icon = "music.png"
    # 插件版本
    plugin_version = "2.8.0"
    # 插件作者
    plugin_author = "xheia"
    # 作者主页
    author_url = "https://github.com/xheia/MoviePilot-Plugins"
    # 插件配置项ID前缀
    plugin_config_prefix = CONFIG_PREFIX
    # 加载顺序
    plugin_order = 17
    # 可使用的用户级别
    auth_level = 1

    # 配置（init_plugin 时从宿主读取）
    _config: Dict[str, Any] = {}
    _cron: Optional[str] = None
    _media_server: List[str] = []
    _exact_match = True
    #: 订阅人（写到宿主订阅记录的 username 上）
    _subscribe_user = DEFAULT_SUBSCRIBE_USER
    #: 订阅并发数（1-8）：并行做搜索 / 识别 / 订阅的条数
    _subscribe_workers = 2
    #: 内置行为（不再提供开关）：曲库索引与「订阅即入队」恒开
    _immediate_search = True
    _library_index = True
    _ncm_api_url = DEFAULT_NCM_API_URL
    #: 统一歌单列表（每行一条，平台自动识别）
    _playlists = ""
    _wy_daily_list = False
    _wy_daily_song = False
    #: QQ 音乐推荐歌单（匿名直连官方接口，无需登录）
    _qq_recommend_enabled = False
    _qq_recommend_count = 3
    _qq_recommend_track_limit = 100

    # 运行时
    netease: Optional[NeteaseClient] = None
    _subscriber: Optional[MusicSubscriber] = None
    _pending: Optional[PendingStore] = None
    _history: Optional[HistoryStore] = None
    #: 当前网易云账号昵称
    _username: Optional[str] = None
    #: 媒体服务器配置与可选项（宿主的媒体服务器列表）
    media_config: Dict[str, Any] = {}
    media_list: List[Dict[str, str]] = []
    #: 本轮同步收集到的缺失曲目：键（歌手 歌名）-> 带来源的条目
    _round_missing: Dict[str, Dict[str, Any]] = {}
    #: 同步互斥：类级非阻塞锁（等一轮同步要好几分钟，排队没有意义）
    _sync_lock: Lock = Lock()
    #: 是否有同步正在运行（供状态接口与数据页展示）
    _syncing: bool = False

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------

    def init_plugin(self, config: dict = None):
        """装载配置、刷新登录态、按需注册定时同步。"""
        self._config = normalize(config)
        cfg = self._config
        self._cron = cfg["cron"]
        self._media_server = list(cfg["media_server"])
        self._exact_match = cfg["exact_match"]
        self._subscribe_user = cfg["subscribe_user"] or DEFAULT_SUBSCRIBE_USER
        self._subscribe_workers = cfg["subscribe_workers"]
        self._ncm_api_url = cfg["ncm_api_url"] or DEFAULT_NCM_API_URL
        self._playlists = cfg["playlists"]
        self._wy_daily_list = cfg["wy_daily_list"]
        self._wy_daily_song = cfg["wy_daily_song"]
        self._qq_recommend_enabled = cfg["qq_recommend_enabled"]
        self._qq_recommend_count = cfg["qq_recommend_count"]
        self._qq_recommend_track_limit = cfg["qq_recommend_track_limit"]
        # 曲库索引与「订阅即入队」是内置行为，不再提供开关
        self._immediate_search = True
        self._library_index = True

        # 每次载入配置都换一份新的运行时对象，避免旧缓存跨配置复用
        self.netease = NeteaseClient(base_url=self._ncm_api_url, data_path=self.get_data_path())
        self._subscriber = MusicSubscriber(username=self._subscribe_user)
        self._pending = PendingStore(self.get_data, self.save_data)
        self._history = HistoryStore(self.get_data, self.save_data)
        self._round_missing = {}

        mediaserver_configs = ServiceConfigHelper.get_mediaserver_configs()
        self.media_config = {conf.name: conf for conf in mediaserver_configs if conf.enabled}
        self.media_list = [
            {"title": conf.name, "value": conf.name}
            for conf in mediaserver_configs
            if conf.enabled
        ]

        # 登录态：读 ncm-api 里的网易云 Cookie（只支持扫码登录）
        self._username = self.netease.login_status()

    def get_state(self) -> bool:
        """插件是否生效由宿主的插件开关决定，配置页不再提供第二道开关。"""
        return True

    @staticmethod
    def get_command() -> List[Dict[str, Any]]:
        """本插件不注册远程命令。"""
        return []

    def get_service(self) -> List[Dict[str, Any]]:
        """按 cron 配置注册定时同步。"""
        if not (self._cron or "").strip():
            return []
        try:
            trigger = CronTrigger.from_crontab(self._cron.strip())
        except Exception as error:  # noqa: BLE001 - cron 非法时只跳过定时
            logger.error(f"定时表达式非法（{self._cron}）：{error}")
            self.systemmessage.put(f"定时表达式非法：{self._cron}", title=self.plugin_name)
            return []
        return [{
            "id": f"{CONFIG_PREFIX}sync",
            "name": f"{self.plugin_name}同步",
            "trigger": trigger,
            "func": self._run_sync,
        }]

    def stop_service(self):
        """一次性任务由 daemon Timer 承载，宿主卸载时无需清理调度器。"""
        return None

    # ------------------------------------------------------------------
    # 页面与接口声明
    # ------------------------------------------------------------------

    @staticmethod
    def get_render_mode() -> Tuple[str, str]:
        """使用 Vue 联邦组件渲染（配置页与数据页都在 frontend/dist）。"""
        return "vue", "frontend/dist/assets"

    def get_form(self) -> Tuple[Optional[List[dict]], Dict[str, Any]]:
        """Vue 模式下表单为 None，第二项返回默认配置（供宿主与旧版前端兜底）。"""
        return None, defaults()

    def get_page(self) -> Optional[List[dict]]:
        """Vue 模式下详情页由前端组件经 API 渲染。"""
        return None

    def get_api(self) -> List[Dict[str, Any]]:
        """注册插件接口，完整路径为 ``/api/v1/plugin/MusicSubscribe/<path>``。"""
        return [
            {"path": "/status", "endpoint": self.api_status, "methods": ["GET"],
             "auth": "bear", "summary": "查询运行状态、登录态、清单概览"},
            {"path": "/probe", "endpoint": self.api_probe, "methods": ["GET"],
             "auth": "bear", "summary": "探测 ncm-api 连通性"},
            {"path": "/qrcode", "endpoint": self.api_qrcode, "methods": ["POST"],
             "auth": "bear", "summary": "获取网易云扫码登录二维码"},
            {"path": "/qrcode/status", "endpoint": self.api_qrcode_status, "methods": ["GET"],
             "auth": "bear", "summary": "查询扫码状态，成功后自动保存登录"},
            {"path": "/logout", "endpoint": self.api_logout, "methods": ["POST"],
             "auth": "bear", "summary": "退出网易云登录并清除本地凭证"},
            {"path": "/run", "endpoint": self.api_run, "methods": ["POST"],
             "auth": "bear", "summary": "立即运行一次同步"},
            {"path": "/pending", "endpoint": self.api_pending, "methods": ["GET"],
             "auth": "bear", "summary": "查询库内缺失曲目清单"},
            {"path": "/pending/subscribe", "endpoint": self.api_pending_subscribe,
             "methods": ["POST"], "auth": "bear",
             "summary": "把勾选的曲目或专辑推送到音乐订阅"},
            {"path": "/pending/remove", "endpoint": self.api_pending_remove,
             "methods": ["POST"], "auth": "bear", "summary": "从清单移除勾选的记录"},
            {"path": "/pending/clear", "endpoint": self.api_pending_clear,
             "methods": ["POST"], "auth": "bear", "summary": "清理清单（全部 / 仅失败记录）"},
            {"path": "/history", "endpoint": self.api_history, "methods": ["GET"],
             "auth": "bear", "summary": "查询订阅历史（仅订阅成功的条目）"},
            {"path": "/history/clear", "endpoint": self.api_history_clear,
             "methods": ["POST"], "auth": "bear", "summary": "清空订阅历史"},
            {"path": "/check", "endpoint": self.api_check, "methods": ["GET"],
             "auth": "bear", "summary": "一键自检：服务连通、媒体服务器、歌单格式与订阅前置"},
            {"path": "/playlists/test", "endpoint": self.api_playlists_test,
             "methods": ["POST"], "auth": "bear", "summary": "测试读取一条歌单并返回曲目数"},
            {"path": "/recommendations", "endpoint": self.api_recommendations,
             "methods": ["GET"], "auth": "bear", "summary": "读取 QQ / 网易云的推荐歌单供勾选"},
            {"path": "/recommendations/add", "endpoint": self.api_recommendations_add,
             "methods": ["POST"], "auth": "bear", "summary": "把勾选的推荐歌单写入列表并可选立即同步"},
        ]

    # ------------------------------------------------------------------
    # 配置与内部工具
    # ------------------------------------------------------------------

    def _save_config(self, **overrides) -> None:
        """把配置（含覆盖项）写回宿主。"""
        data = normalize({**self._config, **overrides})
        self._config = data
        try:
            self.update_config(data)
        except Exception as error:  # noqa: BLE001
            logger.error(f"保存配置失败：{error}")

    def _schedule_once(self, func: Callable[..., Any], **kwargs) -> None:
        """3 秒后跑一次；用 daemon Timer，避免每点一次就泄漏一个调度器线程。"""
        timer = threading.Timer(3.0, func, kwargs=kwargs)
        timer.daemon = True
        timer.start()

    def _netease(self) -> NeteaseClient:
        """取网易云客户端（同步流程之外调用时按需创建）。"""
        if self.netease is None:
            self.netease = NeteaseClient(
                base_url=self._ncm_api_url, data_path=self.get_data_path())
        return self.netease

    def _store(self) -> PendingStore:
        """取待订阅清单。"""
        if self._pending is None:
            self._pending = PendingStore(self.get_data, self.save_data)
        return self._pending

    def _subscribes(self) -> MusicSubscriber:
        """取订阅器（按当前配置携带订阅人）。"""
        if self._subscriber is None:
            self._subscriber = MusicSubscriber(username=self._subscribe_user)
        return self._subscriber

    def _history_store(self) -> HistoryStore:
        """取订阅历史。"""
        if self._history is None:
            self._history = HistoryStore(self.get_data, self.save_data)
        return self._history

    @staticmethod
    def _now() -> str:
        return datetime.now(tz=pytz.timezone(settings.TZ)).strftime("%Y-%m-%d %H:%M:%S")

    # ------------------------------------------------------------------
    # 查询类接口
    # ------------------------------------------------------------------

    def api_status(self, api_url: Optional[str] = None) -> Dict[str, Any]:
        """运行状态：开关、登录态、媒体服务器、清单与上次同步概览。"""
        if api_url:
            # 配置页允许在保存之前用表单里正在编辑的地址复查登录态
            client = NeteaseClient(base_url=api_url, data_path=self.get_data_path())
            username = client.login_status()
        else:
            username = self._netease().login_status()
        self._username = username
        return {
            "code": 0,
            "version": self.plugin_version,
            "plugin_name": self.plugin_name,
            "enabled": True,
            "running": self._syncing,
            "username": username or "",
            "logged_in": bool(username),
            "ncm_api_url": self._ncm_api_url,
            "media_servers": list(self.media_list),
            "selected_servers": list(self._media_server),
            "config": dict(self._config),
            "stats": self.get_data(SYNC_STATS_KEY) or {},
            "pending": self._store().summary(),
            "history": self._history_store().summary(),
            "platforms": list_platforms(self._config),
        }

    def api_probe(self, api_url: Optional[str] = None) -> Dict[str, Any]:
        """探测 ncm-api 连通性。"""
        base = api_url or self._ncm_api_url
        try:
            version = NeteaseClient(base_url=base, data_path=self.get_data_path()).ping()
        except NeteaseError as error:
            return {"code": 1, "message": f"连接失败：{error}"}
        return {"code": 0, "message": f"ncm-api 连接正常（版本 {version}）", "version": version}

    # ------------------------------------------------------------------
    # 一键自检 / 歌单测试读取
    # ------------------------------------------------------------------

    def _platform_config(self) -> Dict[str, Any]:
        """平台适配器需要的配置（含登录凭证的落盘目录）。"""
        return {**self._config, "data_path": self.get_data_path()}

    def _needs_ncm_api(self) -> bool:
        """本轮是否真的会用到 ncm-api（网易云歌单或每日推荐）。

        只开 QQ 推荐歌单时不需要部署 / 填写 ncm-api，自检也不该报红。
        """
        if self._wy_daily_list or self._wy_daily_song:
            return True
        entries, _ = parse_playlists(self._playlists)
        return any(item["platform"] == "netease" for item in entries)

    def _preflight(self) -> Tuple[bool, List[str]]:
        """运行同步前的硬条件；返回 ``(是否可运行, 阻塞原因)``。"""
        reasons: List[str] = []
        entries, _ = parse_playlists(self._playlists)
        if not entries and not (self._wy_daily_list or self._wy_daily_song
                                or self._qq_recommend_enabled):
            reasons.append("还没有配置歌单：在「歌单列表」里粘贴歌单链接或写 ID:名称")
        if not self._media_server:
            reasons.append("还没有选择媒体服务器：在「基本设置」里选择 Plex / Emby")
        if self._needs_ncm_api() and not (self._ncm_api_url or "").strip():
            reasons.append("还没有填写 ncm-api 服务地址")
        return (not reasons), reasons

    def api_check(self) -> Dict[str, Any]:
        """一键自检：ncm-api、媒体服务器、歌单逐行格式、Spotify 凭据、宿主音乐能力。

        每一项返回 ``state``（ok / warn / error）、可读结果与修复提示，
        配置页直接渲染，避免「配完了点运行却什么都没发生」。
        """
        checks: List[Dict[str, Any]] = []

        def add(key: str, title: str, state: str, message: str, hint: str = "") -> None:
            checks.append({"key": key, "title": title, "state": state,
                           "message": message, "hint": hint})

        # 1. ncm-api 真实连通（不是「填了地址就算可用」）；本轮用不到就跳过
        if not self._needs_ncm_api():
            add("ncm", "ncm-api 服务", "ok", "本轮未用到网易云歌单，无需 ncm-api",
                "以后添加网易云歌单或每日推荐时，再填写服务地址")
        else:
            try:
                version = NeteaseClient(
                    base_url=self._ncm_api_url, data_path=self.get_data_path()).ping()
                if is_example_api_url(self._ncm_api_url):
                    add("ncm", "ncm-api 服务", "warn", f"连通（版本 {version}），但仍是示例地址",
                        "请把地址改成自己机器的 IP 或 compose 服务名，否则换台机器就失效")
                else:
                    add("ncm", "ncm-api 服务", "ok", f"连通（版本 {version}）")
            except Exception as error:  # noqa: BLE001
                add("ncm", "ncm-api 服务", "error", f"连接失败：{error}",
                    "检查容器是否运行、端口是否映射到 1630、MoviePilot 能否访问该地址")

        # 2. 媒体服务器
        if not self._media_server:
            add("server", "媒体服务器", "error", "未选择",
                "到「基本设置」选择至少一台已启用的 Plex / Emby")
        else:
            missing = [name for name in self._media_server if name not in self.media_config]
            if missing:
                add("server", "媒体服务器", "error",
                    f"选中的服务器已不存在或未启用：{'、'.join(missing)}",
                    "到「设置 → 媒体服务器」确认后重新选择")
            else:
                add("server", "媒体服务器", "ok",
                    f"已选择 {len(self._media_server)} 台：{'、'.join(self._media_server)}")

        # 3. 歌单列表逐行校验
        entries, errors = parse_playlists(self._playlists)
        if errors:
            detail = "；".join(f"第{e['line']}行：{e['error']}" for e in errors[:3])
            add("playlists", "歌单列表", "error",
                f"{len(entries)} 条可用，{len(errors)} 行不合法", detail)
        elif not entries and not (self._wy_daily_list or self._wy_daily_song
                                  or self._qq_recommend_enabled):
            add("playlists", "歌单列表", "error", "列表为空",
                "每行一条：直接粘贴歌单链接，或写「歌单ID:播放列表名」")
        elif not entries:
            add("playlists", "歌单列表", "warn", "列表为空，仅配置了推荐 / 每日推荐",
                "推荐内容每轮会变，建议至少再配一个固定歌单")
        else:
            sources: Dict[str, int] = {}
            for item in entries:
                sources[item["platform"]] = sources.get(item["platform"], 0) + 1
            summary = "、".join(f"{platform_label(k)} {v} 个" for k, v in sources.items())
            add("playlists", "歌单列表", "ok", f"{len(entries)} 条：{summary}")

        # 4. 用到 Spotify 时才检查凭据
        if any(item["platform"] == "spotify" for item in entries):
            adapter = get_platform("spotify", self._platform_config())
            if adapter.available:
                add("spotify", "Spotify 凭据", "ok", "已填写 Client ID / Secret",
                    "歌单必须是公开的；私密歌单需要 OAuth 用户授权，插件不支持")
            else:
                add("spotify", "Spotify 凭据", "error", adapter.unavailable_reason,
                    "到 developer.spotify.com/dashboard 创建 App 后填入高级设置")

        # 5. QQ 音乐推荐歌单（仅开启时提示：说明全量替换与额外耗时）
        if self._qq_recommend_enabled:
            add("qq_recommend", "QQ 推荐歌单", "ok",
                f"每轮取 {self._qq_recommend_count} 个推荐歌单、每个最多 "
                f"{self._qq_recommend_track_limit} 首，合并进「{QQ_RECOMMEND_PLAYLIST}」全量替换",
                f"匿名直连官方接口、无需登录；QQ 限速 1 次 / 5 秒，"
                f"一轮约多花 {self._qq_recommend_count * 5} 秒")

        # 6. 宿主音乐订阅能力（元数据源由宿主设置决定，插件无法代配）
        try:
            from app.chain.media import MediaChain
            has_music = callable(getattr(MediaChain, "search_music", None))
        except Exception:  # noqa: BLE001
            has_music = False
        if has_music:
            add("host", "宿主音乐订阅", "ok", "宿主提供音乐搜索 / 识别接口",
                "搜哪些库由「设置 → 音乐元数据源」决定；没启用元数据源会订阅失败")
        else:
            add("host", "宿主音乐订阅", "error", "宿主没有音乐搜索接口",
                "请升级 MoviePilot 到支持音乐订阅的版本")

        ready = all(item["state"] != "error" for item in checks)
        return {
            "code": 0,
            "ready": ready,
            "checks": checks,
            "playlists": [
                {"line": item.get("line"), "platform": item["platform"],
                 "name": item["name"], "identifier": item["identifier"]}
                for item in entries
            ],
            "errors": errors,
        }

    def api_playlists_test(self, request: dict = None) -> Dict[str, Any]:
        """测试读取一行歌单配置，返回曲目数与前几首（保存前就能验证配置对不对）。"""
        data = request if isinstance(request, dict) else {}
        line = str(data.get("line") or "").strip()
        if not line:
            return {"code": 1, "message": "请先填一行歌单配置"}
        item = parse_playlist_entry(line)
        if item["error"]:
            return {"code": 1, "message": item["error"]}
        try:
            adapter = get_platform(item["platform"], self._platform_config())
        except PlatformError as error:
            return {"code": 1, "message": str(error)}
        if not adapter.available:
            return {"code": 1, "message": adapter.unavailable_reason or "该平台缺少前置配置"}
        try:
            name, tracks = adapter.fetch_playlist(item["identifier"], item["name"])
        except Exception as error:  # noqa: BLE001
            hint = ("确认歌单是公开的、ID 没写错"
                    if item["platform"] != "spotify"
                    else "确认 Client ID / Secret 正确，且歌单是公开的")
            return {"code": 1, "message": f"读取失败：{error}", "hint": hint}
        return {
            "code": 0,
            "message": f"读取成功：{name}（{len(tracks)} 首）",
            "name": name,
            "count": len(tracks),
            "sample": [track.title for track in tracks[:3]],
        }

    # ------------------------------------------------------------------
    # 推荐歌单勾选（v2.8.0）
    # ------------------------------------------------------------------

    def api_recommendations(self, platform: str = "qq", limit: int = 10) -> Dict[str, Any]:
        """读取推荐歌单供配置页勾选。

        QQ 匿名直连官方 PlaylistSquare；网易云走 ncm-api 的匿名 ``/personalized``，
        失败时回退需登录的 ``/recommend/resource``，并通过 ``hint`` 告诉用户。
        """
        name = str(platform or "qq").strip().lower()
        if name not in ("qq", "netease"):
            return {"code": 1, "message": "平台只支持 qq / netease"}
        try:
            size = int(limit)
        except (TypeError, ValueError):
            size = 10
        size = max(1, min(size, 30))
        try:
            adapter = get_platform(name, self._platform_config())
            if not adapter.available:
                return {"code": 1, "message": adapter.unavailable_reason or "该平台缺少前置配置"}
            items, hint = adapter.recommend_playlists_detail(size)
        except Exception as error:  # noqa: BLE001 - 外部接口异常转成可读返回
            hint = ("网易云推荐歌单需要扫码登录，请到「高级设置」登录"
                    if name == "netease" and not self._username else "")
            return {"code": 1, "message": f"读取推荐歌单失败：{error}", "hint": hint}
        if not items:
            return {"code": 1, "message": "推荐歌单返回为空，请稍后重试或换个平台", "hint": hint}
        return {
            "code": 0,
            "platform": name,
            "items": items,
            "hint": hint,
            "message": f"取到 {len(items)} 个推荐歌单",
        }

    def api_recommendations_add(self, request: dict = None) -> Dict[str, Any]:
        """把勾选的推荐歌单写成普通歌单行，可选立即触发一轮同步。

        追加到 ``playlists`` 而不是另存一份配置：后续走完全相同的同步、自检、
        测试读取与缺歌订阅链路。按「平台 + 标识」去重，歌单名里的冒号 / 注释符
        会被替换成空格，避免破坏单行配置格式。
        """
        data = request if isinstance(request, dict) else {}
        items = data.get("items")
        if not isinstance(items, list) or not items:
            return {"code": 1, "message": "请先勾选至少一个推荐歌单"}

        raw = str(self._playlists or "").replace("\r\n", "\n").rstrip()
        lines = raw.split("\n") if raw else []
        entries, _ = parse_playlists(raw)
        existing = {(item["platform"], item["identifier"]) for item in entries}
        added: List[Dict[str, str]] = []
        skipped: List[Dict[str, str]] = []

        for entry in items:
            if not isinstance(entry, dict):
                continue
            platform = str(entry.get("platform") or "").strip().lower()
            identifier = str(entry.get("identifier") or "").strip()
            name = re.sub(r"[:：#\r\n]+", " ", str(entry.get("name") or "")).strip()
            if (platform not in ("qq", "netease")
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", identifier)
                    or not name):
                skipped.append({"identifier": identifier, "reason": "歌单标识或名称不合法"})
                continue
            key = (platform, identifier)
            if key in existing:
                skipped.append({"identifier": identifier, "reason": "已在歌单列表中"})
                continue
            lines.append(f"{platform}:{identifier}:{name}")
            existing.add(key)
            added.append({"platform": platform, "identifier": identifier, "name": name})

        if not added:
            return {"code": 1, "message": "没有可加入的歌单", "added": [], "skipped": skipped}

        playlists = "\n".join(line for line in lines if line.strip()).strip()
        self._save_config(playlists=playlists)
        # update_config 只改配置字典；运行时缓存的 _playlists 必须同步刷新，
        # 否则紧接着的 api_run 前置校验仍会读到旧列表。
        self._playlists = self._config.get("playlists", playlists)

        result: Dict[str, Any] = {
            "code": 0,
            "message": (f"已加入 {len(added)} 个歌单"
                        + (f"，跳过 {len(skipped)} 个" if skipped else "")),
            "added": added,
            "skipped": skipped,
            "playlists": self._playlists,
        }
        if bool(data.get("run")):
            ready, reasons = self._preflight()
            if ready:
                self._schedule_once(self._run_sync)
                result.update({"run": True, "run_message": "已触发同步，将在 3 秒后开始"})
            else:
                result.update({"run": False,
                               "run_message": "歌单已保存，但暂不能同步：" + "；".join(reasons)})
        return result

    def api_qrcode(self) -> Dict[str, Any]:
        """生成扫码登录二维码。"""
        try:
            key, qrimg = self._netease().qrcode()
        except NeteaseError as error:
            return {"code": 1, "message": str(error)}
        return {"code": 0, "message": "请使用网易云音乐 App 扫码", "key": key, "qrimg": qrimg}

    def api_qrcode_status(self, key: str = "") -> Dict[str, Any]:
        """查询扫码状态，登录成功后刷新账号昵称。"""
        if not key:
            return {"code": 1, "message": "缺少二维码 key"}
        try:
            result = self._netease().qrcode_status(key)
        except NeteaseError as error:
            return {"code": 1, "message": str(error)}
        if result.get("logged_in"):
            self._username = self._netease().login_status()
        return {
            "code": 0,
            "status": result.get("code"),
            "message": result.get("message") or "",
            "logged_in": bool(result.get("logged_in")),
            "username": self._username or "",
        }

    def api_logout(self) -> Dict[str, Any]:
        """退出网易云登录（按钮动作）。"""
        try:
            self._netease().logout()
        except Exception as error:  # noqa: BLE001 - 退出登录失败也要清理本地凭证
            logger.error(f"退出登录失败：{error}")
        self._username = None
        return {"code": 0, "message": "已退出网易云登录"}

    def api_run(self) -> Dict[str, Any]:
        """立即运行一次同步（先做前置校验，3 秒后执行）。"""
        ready, reasons = self._preflight()
        if not ready:
            return {"code": 1, "message": "还不能运行：" + "；".join(reasons)}
        self._schedule_once(self._run_sync)
        return {"code": 0, "message": "已触发同步，将在 3 秒后开始"}

    # ------------------------------------------------------------------
    # 待订阅清单接口
    # ------------------------------------------------------------------

    @staticmethod
    def _host_music_ready() -> bool:
        """宿主是否提供音乐搜索 / 识别接口（缺元数据源时订阅必然失败）。"""
        try:
            from app.chain.media import MediaChain
            return callable(getattr(MediaChain, "search_music", None))
        except Exception:  # noqa: BLE001
            return False

    @classmethod
    def _subscribability(cls, record: Dict[str, Any], target: str) -> Tuple[bool, str]:
        """订阅前判断这条记录是否「可公开订阅」，返回 ``(是否可推, 说明)``。

        只做插件能确定的部分：歌名、专辑粒度所需信息、宿主音乐接口是否具备。
        识别结果是否音乐来源、专辑曲目总数是否已知，由订阅链在推送时继续把关。
        """
        if not record.get("title"):
            return False, "缺少歌曲名，无法订阅"
        if not cls._host_music_ready():
            return False, "宿主没有音乐搜索接口，请升级 MoviePilot 或启用音乐元数据源"
        if target == TARGET_ALBUM and not record.get("album"):
            return False, "缺少专辑信息，这条只能按单曲订阅"
        if target == TARGET_ALBUM:
            return True, "可按整张专辑订阅（宿主需确认专辑曲目总数）"
        return True, "可按单曲订阅" if record.get("album") else "只能按单曲订阅（无专辑信息）"

    def api_pending(self, scope: str = "all") -> Dict[str, Any]:
        """查询清单；``scope`` 取 ``all`` / ``failed``（仅订阅失败的记录）。

        每条记录附带订阅粒度标注：``granularity``、``album_subscribable`` 与
        ``subscribe_note``，数据页据此把「只能按单曲」的行标出来，不让用户白点。
        """
        records = self._store().records()
        mode = (scope or "all").strip().lower()
        if mode == "failed":
            records = [item for item in records if (item.get("subscribe_message") or "")]
        host_ready = self._host_music_ready()
        now = time.time()
        for item in records:
            # 失败冷却剩余秒数（0 表示可以再次订阅）
            try:
                retry_at = float(item.get("retry_at") or 0)
            except (TypeError, ValueError):
                retry_at = 0
            item["retry_in"] = max(0, int(retry_at - now)) if retry_at > now else 0
            album_ok = bool(item.get("album")) and (
                item.get("album_subscribable") is not False)
            item["album_subscribable"] = album_ok and host_ready
            item["granularity"] = TARGET_ALBUM if item["album_subscribable"] else TARGET_SONG
            if not host_ready:
                item["subscribe_note"] = "宿主未启用音乐搜索，订阅会失败"
            elif item["album_subscribable"]:
                item["subscribe_note"] = "可按专辑或单曲订阅"
            else:
                item["subscribe_note"] = "只能按单曲订阅（缺专辑信息）"
        return {
            "code": 0,
            "items": records,
            "summary": self._store().summary(),
            "stats": self.get_data(SYNC_STATS_KEY) or {},
            "running": self._syncing,
            "history": self._history_store().summary(),
            "host_music_ready": host_ready,
            "targets": [{"value": TARGET_SONG, "label": "歌曲"},
                        {"value": TARGET_ALBUM, "label": "专辑"}],
        }

    def api_pending_subscribe(self, request: dict = None) -> Dict[str, Any]:
        """把勾选的条目推送到音乐订阅。

        body: ``{"items": [{"seq": 1, "target": "song|album",
        "cover_seqs": [2, 3]}, ...]}``；同一序号只会按一种粒度订阅。
        ``cover_seqs`` 用于「整张专辑一键订阅」：专辑订阅成功后，同专辑的其它
        缺歌一并移出清单，不再重复订阅同一个专辑。

        流程：可订性校验 → 预查宿主订阅列表去重 → 失败冷却跳过
        → 有界并行订阅 → 主线程统一落盘 → 成功即入宿主原生搜索队列。
        """
        data = request if isinstance(request, dict) else {}
        items = data.get("items")
        if not isinstance(items, list) or not items:
            return {"code": 1, "message": "请先勾选要订阅的歌曲或专辑"}

        targets: Dict[int, str] = {}
        covers: Dict[int, List[int]] = {}
        for item in items:
            if not isinstance(item, dict):
                continue
            try:
                seq = int(item.get("seq"))
            except (TypeError, ValueError):
                continue
            target = str(item.get("target") or TARGET_SONG).lower()
            targets[seq] = TARGET_ALBUM if target == TARGET_ALBUM else TARGET_SONG
            covered: List[int] = []
            for value in item.get("cover_seqs") or []:
                try:
                    covered.append(int(value))
                except (TypeError, ValueError):
                    continue
            if covered:
                covers[seq] = covered
        if not targets:
            return {"code": 1, "message": "勾选内容不规范，未执行订阅"}

        records = self._store().select(list(targets))
        if not records:
            return {"code": 1, "message": "清单里没有对应的记录，可能已被移除"}

        subscriber = self._subscribes()
        subscriber.reset()
        now = self._now()
        # 宿主订阅列表 / 完成历史里已有的（按订阅标题匹配），直接算已在订阅中
        existing = self._host_subscription_keys()
        todo: List[Tuple[Dict[str, Any], str]] = []
        results: List[Dict[str, Any]] = []
        history_items: List[Dict[str, Any]] = []
        done_seqs: List[int] = []
        updates: List[Dict[str, Any]] = []
        succeeded = failed = skipped = 0
        sub_ids: List[int] = []
        check_notes: Dict[int, str] = {}

        def finish(record: Dict[str, Any], result: Dict[str, Any], target: str) -> None:
            """汇总一条订阅结果（只在主线程调用，避免并发写账本）。"""
            nonlocal succeeded, failed
            seq = int(record.get("seq") or 0)
            if result.get("ok"):
                done_seqs.append(seq)
                # 整张专辑订阅成功：同专辑的其它缺歌一并出清单，不重复订阅
                for covered in covers.get(seq, []):
                    done_seqs.append(covered)
                    results.append({
                        "seq": covered, "title": record.get("title"),
                        "target": TARGET_ALBUM, "ok": True,
                        "message": "已随整张专辑订阅完成",
                        "check": "同一专辑的其它缺歌，无需重复订阅"})
                sub_ids.append(int(result.get("id") or 0))
                history_items.append({
                    "key": record.get("key") or "",
                    "title": record.get("title") or "",
                    "artist": record.get("artist") or "",
                    "album": record.get("album") or "",
                    "duration_text": record.get("duration_text") or "",
                    "target": target,
                    "music_type": result.get("type") or "",
                    "subscribe_id": int(result.get("id") or 0),
                    "keyword": result.get("keyword") or "",
                    "source": result.get("source") or "",
                    "media_id": str(result.get("media_id") or ""),
                    "links": result.get("links") or {},
                    "origin": record.get("source") or "",
                    "playlist": record.get("playlist") or "",
                    "user": self._subscribe_user,
                    "time": now,
                })
                succeeded += 1
            else:
                # 失败留清单并进入冷却，到点前不再重复请求
                failed += 1
                updates.append({
                    "key": record.get("key") or "",
                    "subscribe_message": result.get("message") or "",
                    "retry_at": round(time.time() + RETRY_COOLDOWN, 3),
                })
            results.append({
                "seq": record.get("seq"),
                "title": record.get("title"),
                "target": target,
                "ok": bool(result.get("ok")),
                "message": result.get("message") or "",
                "check": check_notes.get(seq, ""),
            })

        for record in records:
            seq = int(record.get("seq") or 0)
            target = targets.get(seq, TARGET_SONG)
            # 失败冷却未到期：整条跳过，不再打接口
            retry_at = float(record.get("retry_at") or 0)
            if retry_at > time.time():
                remain = int((retry_at - time.time()) // 60) + 1
                skipped += 1
                results.append({
                    "seq": seq, "title": record.get("title"), "target": target,
                    "ok": False, "message": f"上次订阅失败，约 {remain} 分钟后自动重试"})
                continue
            # 订阅前可订性校验：不可订的条目标出原因且不打宿主接口
            can_subscribe, note = self._subscribability(record, target)
            check_notes[seq] = note
            if not can_subscribe:
                failed += 1
                results.append({
                    "seq": seq, "title": record.get("title"), "target": target,
                    "ok": False, "message": note, "check": note})
                continue
            display = self._display_of(record, target)
            if compact_text(display) in existing:
                # 宿主订阅列表里已有：不再重复订阅，直接出清单并入历史
                logger.info(f"音乐订阅已存在（宿主订阅列表命中）：{display}")
                finish(record, {"ok": True, "id": int(record.get("subscribe_id") or 0),
                                "type": MUSIC_TYPES.get(target, ""),
                                "keyword": display, "message": "宿主订阅列表里已存在"},
                       target)
                continue
            todo.append((record, target))

        if todo:
            workers = max(1, int(self._subscribe_workers or 1))
            if workers > 1 and len(todo) > 1:
                # 有界并行：搜索 / 识别 / 订阅三步都是网络往返
                with ThreadPoolExecutor(max_workers=workers,
                                        thread_name_prefix="ms-subscribe") as executor:
                    futures = {
                        executor.submit(subscriber.subscribe, self._track_of(record), target,
                                        self._source_label_of(record)):
                            (record, target)
                        for record, target in todo
                    }
                    for future in as_completed(futures):
                        record, target = futures[future]
                        try:
                            result = future.result()
                        except Exception as error:  # noqa: BLE001 - 单条异常不影响其它
                            result = subscriber.fail(f"订阅失败：{error}")
                        finish(record, result, target)
            else:
                for record, target in todo:
                    try:
                        result = subscriber.subscribe(self._track_of(record), target,
                                                      self._source_label_of(record))
                    except Exception as error:  # noqa: BLE001
                        result = subscriber.fail(f"订阅失败：{error}")
                    finish(record, result, target)

        # 统一落盘：一次读-改-写完成「失败原因 + 移除成功行」，再写历史
        self._store().flush(updates, done_seqs)
        if history_items:
            self._history_store().add(history_items)

        queued = 0
        if self._immediate_search and sub_ids:
            queued = self._queue_immediate_search(sub_ids)

        logger.info(
            f"缺失曲目订阅完成：成功 {succeeded}，失败 {failed}，跳过 {skipped}"
            f"（清单剩余 {self._store().summary()['total']} 条待处理，"
            f"订阅历史累计 {self._history_store().summary()['total']} 条"
            + (f"，{queued} 个订阅已入宿主搜索队列" if queued else "") + "）")
        return {
            "code": 0,
            "message": f"订阅完成：成功 {succeeded}，失败 {failed}"
                       + (f"，{skipped} 条冷却中" if skipped else ""),
            "results": results,
            "summary": self._store().summary(),
            "history": self._history_store().summary(),
            "search_queued": queued,
        }

    # ------------------------------------------------------------------
    # 订阅辅助：宿主订阅列表预查、立即搜索、清单字段
    # ------------------------------------------------------------------

    @staticmethod
    def _track_of(record: Dict[str, Any]) -> Track:
        """清单记录还原成 :class:`Track`（歌手按「、」拆回多歌手）。"""
        artists = [name for name in str(record.get("artist") or "").split("、") if name]
        try:
            duration = int(record.get("duration") or 0)
        except (TypeError, ValueError):
            duration = 0
        return Track(
            title=record.get("title") or "",
            artists=artists,
            album=record.get("album") or "",
            duration=duration,
            platform=(record.get("platform") or record.get("source") or "").strip().lower(),
            source_id=str(record.get("source_id") or ""),
            album_id=str(record.get("album_id") or ""),
        )

    @staticmethod
    def _display_of(record: Dict[str, Any], target: str) -> str:
        """与订阅时一致的显示名（用于和宿主订阅列表对标题）。"""
        artist = str(record.get("artist") or "")
        title = str(record.get("title") or "")
        if target == TARGET_ALBUM:
            return record.get("album") or title
        return f"{artist} {title}".strip() if artist else title

    def _source_label_of(self, record: Dict[str, Any]) -> str:
        """写到宿主订阅记录 ``source`` 上的来源标签，便于在订阅列表里追溯。"""
        server = str(record.get("server") or "").strip() or "-"
        playlist = str(record.get("playlist") or "").strip() or "-"
        return f"{self._subscribe_user}:{server}/{playlist}"

    def _host_subscription_keys(self) -> set:
        """宿主订阅列表 + 完成历史里已有订阅的标题（紧凑文本），用于去重预查。

        覆盖「提交成功但本地账本还没写」的重启窗口；查询失败时返回空集合，
        由订阅本身的 ``exist_ok`` 兜底。
        """
        try:
            from app.schemas.types import MediaType
            from app.sdk.queries import list_subscription_history, list_subscriptions
        except Exception as error:  # noqa: BLE001 - 宿主过旧则跳过预查
            logger.info(f"宿主不支持订阅查询，跳过预查：{error}")
            return set()
        keys: set = set()
        filters = {"media_types": [MediaType.MUSIC]}
        for query in (list_subscriptions, list_subscription_history):
            try:
                page = 1
                while True:
                    result = query(filters, {"page": page, "count": 100})
                    for item in getattr(result, "items", None) or []:
                        title = getattr(item, "title", None)
                        if title:
                            keys.add(compact_text(title))
                    if not getattr(result, "has_next", False):
                        break
                    page += 1
            except Exception as error:  # noqa: BLE001 - 单个查询失败不影响另一个
                logger.info(f"预查宿主订阅列表失败：{error}")
        return keys

    def _queue_immediate_search(self, sub_ids: List[int]) -> int:
        """把刚订阅成功的条目送入宿主的原生手动搜索队列并唤醒。

        等同用户在 MP 里点「搜索」：走宿主原生持久队列（相同来源、优先级与去重
        语义），不在请求线程里等待站点搜索，另起后台线程唤醒。
        """
        ids = tuple(dict.fromkeys(int(item) for item in sub_ids if int(item or 0) > 0))
        if not ids:
            return 0
        try:
            from app.chain.subscribe import SubscribeChain
            chain = SubscribeChain()
            queue = getattr(chain, "subscription_search_repository", None)
            if queue is None:
                logger.info("宿主没有订阅搜索队列，跳过立即搜索")
                return 0
            queue.enqueue(subscription_ids=ids, source="manual", priority=100)
        except Exception as error:  # noqa: BLE001 - 入队失败不影响订阅结果
            logger.info(f"订阅入队宿主搜索队列失败：{error}")
            return 0

        def _resume() -> None:
            try:
                chain.resume_search_queue(manual_sids=ids, limit=50)
            except Exception as error:  # noqa: BLE001 - 后台唤醒失败只记日志
                logger.info(f"唤醒宿主搜索队列失败：{error}")

        threading.Thread(target=_resume, name="ms-search-queue", daemon=True).start()
        logger.info(f"订阅已入宿主搜索队列：{len(ids)} 个（manual / 优先级 100）")
        return len(ids)

    def _active_subscription_ids(self) -> set:
        """宿主订阅列表里仍在的订阅 ID（订阅历史治理时保护这些条目）。"""
        try:
            from app.schemas.types import MediaType
            from app.sdk.queries import list_subscriptions
        except Exception as error:  # noqa: BLE001 - 宿主过旧则不清理
            logger.info(f"宿主不支持订阅查询，跳过历史清理：{error}")
            return set()
        ids: set = set()
        try:
            page = 1
            while True:
                result = list_subscriptions({"media_types": [MediaType.MUSIC]},
                                            {"page": page, "count": 100})
                for item in getattr(result, "items", None) or []:
                    sub_id = getattr(item, "id", None)
                    if sub_id:
                        ids.add(int(sub_id))
                if not getattr(result, "has_next", False):
                    break
                page += 1
        except Exception as error:  # noqa: BLE001 - 查询失败时保守不清理
            logger.info(f"查询宿主订阅 ID 失败，本轮不清理历史：{error}")
            return set()
        return ids

    def _cleanup_history(self) -> None:
        """订阅历史治理：过期且不在宿主订阅列表的才清理（与同步解耦，失败不影响本轮）。"""
        try:
            removed = self._history_store().prune(
                keep_days=HISTORY_KEEP_DAYS, active_ids=self._active_subscription_ids())
            if removed:
                logger.info(f"订阅历史清理：移除过期历史 {removed} 条")
        except Exception as error:  # noqa: BLE001
            logger.info(f"订阅历史清理失败：{error}")

    def api_pending_remove(self, request: dict = None) -> Dict[str, Any]:
        """从清单移除勾选的记录。"""
        data = request if isinstance(request, dict) else {}
        seqs = data.get("seqs") or []
        if not isinstance(seqs, list) or not seqs:
            return {"code": 1, "message": "请先勾选要移除的记录"}
        removed = self._store().remove(seqs)
        return {"code": 0, "message": f"已移除 {removed} 条", "removed": removed,
                "summary": self._store().summary()}

    def api_pending_clear(self, request: dict = None, scope: str = "all") -> Dict[str, Any]:
        """清理清单：``scope=all`` 全部 / ``scope=failed`` 仅订阅失败的记录。"""
        data = request if isinstance(request, dict) else {}
        mode = str(data.get("scope") or scope or "all").lower()
        removed = self._store().clear(mode)
        label = "订阅失败记录" if mode == "failed" else "全部"
        return {"code": 0, "message": f"已清理{label} {removed} 条", "removed": removed,
                "summary": self._store().summary()}

    # ------------------------------------------------------------------
    # 订阅历史接口
    # ------------------------------------------------------------------

    def api_history(self, keyword: str = "") -> Dict[str, Any]:
        """订阅历史：只含订阅成功的条目。"""
        items = self._history_store().records()
        word = (keyword or "").strip().lower()
        if word:
            items = [
                item for item in items
                if word in str(item.get("title") or "").lower()
                or word in str(item.get("artist") or "").lower()
                or word in str(item.get("album") or "").lower()
            ]
        return {
            "code": 0,
            "items": items,
            "summary": self._history_store().summary(),
        }

    def api_history_clear(self) -> Dict[str, Any]:
        """清空订阅历史（不影响宿主的订阅列表）。"""
        removed = self._history_store().clear()
        return {"code": 0, "message": f"已清空订阅历史 {removed} 条", "removed": removed,
                "summary": self._history_store().summary()}

    # ------------------------------------------------------------------
    # 同步主干
    # ------------------------------------------------------------------

    def _run_sync(self) -> None:
        """同步入口：互斥 + 记账 + 兜底异常，保证数据页始终有本次结果可看。

        手动「立即运行一次」与定时任务可能同时触发，用非阻塞锁挡掉后来者
        （等一轮同步要好几分钟，排队没有意义）。
        """
        if not self._sync_lock.acquire(blocking=False):
            logger.info("已有同步任务正在运行，跳过本次触发")
            stats = dict(self.get_data(SYNC_STATS_KEY) or {})
            stats["skipped_at"] = self._now()
            self.save_data(SYNC_STATS_KEY, stats)
            return
        started = time.time()
        self._syncing = True
        try:
            self._run_sync_inner(started)
        finally:
            self._syncing = False
            self._sync_lock.release()

    def _run_sync_inner(self, started: float) -> None:
        """一轮同步的实际流程（互斥由 :meth:`_run_sync` 保证）。"""
        self._round_missing = {}
        self._subscribes().reset()
        metrics: Dict[str, Any] = {
            "fetch_seconds": 0.0,   # 拉全部歌单快照
            "push_seconds": 0.0,    # 推送播放列表（含建曲库索引）
            "missing_seconds": 0.0,  # 登记缺失曲目
            "library_requests": 0,  # 媒体库请求次数（索引命中后趋近 0）
            "index_entries": 0,     # 曲库索引条数
            "used_index": False,    # 本轮是否走索引
            "reused_snapshot": 0,   # 读取失败、沿用上次快照的歌单数
        }
        stats: Dict[str, Any] = {
            "start_time": self._now(),
            "duration": 0,
            "servers": list(self._media_server or []),
            "playlists": [],
            "missing": 0,
            "error": "",
            "metrics": metrics,
        }
        try:
            self._sync_all(stats, metrics)
        except Exception as error:  # noqa: BLE001 - 异常要在日志与数据页都看得到
            stats["error"] = str(error)
            logger.error(f"歌单同步异常终止：{error}", exc_info=True)
        finally:
            # 所有歌单推完后统一登记缺失曲目，中途出错也不丢已发现的结果
            mark = time.time()
            try:
                stats["missing"] = self._flush_missing()
            except Exception as error:  # noqa: BLE001
                logger.error(f"缺失曲目登记失败：{error}", exc_info=True)
            metrics["missing_seconds"] = round(time.time() - mark, 2)
            stats["duration"] = round(time.time() - started, 1)
            self.save_data(SYNC_STATS_KEY, stats)
            logger.info(
                f"歌单同步结束：耗时 {stats['duration']} 秒，库内缺失 {stats['missing']} 首"
                f"（歌单快照 {metrics['fetch_seconds']} 秒 / 推送 {metrics['push_seconds']} 秒 /"
                f" 媒体库请求 {metrics['library_requests']} 次"
                + (f"，索引 {metrics['index_entries']} 首" if metrics["used_index"] else "")
                + (f"，异常：{stats['error']}" if stats["error"] else "") + "）")
            # 订阅历史治理：与同步解耦，失败不影响本轮结果
            self._cleanup_history()

    def _sync_all(self, stats: Dict[str, Any], metrics: Dict[str, Any]) -> None:
        """先拉全部歌单快照（一轮一次），再分发给各媒体服务器。"""
        if not self._has_source():
            reason = "没有配置任何歌单来源，本轮未同步"
            logger.info(reason)
            stats["error"] = reason
            stats["playlists"].append({
                "server": "-", "source": "-", "name": "-", "status": "error",
                "message": reason,
                "hint": "在配置页「歌单列表」里粘贴歌单链接，或写「歌单ID:播放列表名」"})
            return
        if not self._media_server:
            reason = "没有选择媒体服务器，本轮未同步"
            logger.info(reason)
            stats["error"] = reason
            stats["playlists"].append({
                "server": "-", "source": "-", "name": "-", "status": "error",
                "message": reason,
                "hint": "在配置页「基本设置」里选择至少一台已启用的 Plex / Emby"})
            return

        mark = time.time()
        snapshots, errors = self._fetch_snapshots()
        metrics["fetch_seconds"] = round(time.time() - mark, 2)
        metrics["reused_snapshot"] = sum(
            1 for snap in snapshots.values() if snap.get("stale"))
        for item in errors:
            stats["playlists"].append(item)
        if not snapshots:
            logger.warning("本轮没有可用的歌单快照，跳过推送")

        for name in self._media_server:
            conf = self.media_config.get(name)
            if not conf:
                logger.warning(f"媒体服务器[{name}]不存在或未启用，跳过")
                continue
            server = self._create_server(conf)
            if server is None:
                continue
            if not server.ready:
                reason = f"媒体服务器[{name}]连接不可用，请检查地址与密钥"
                logger.error(reason)
                stats["playlists"].append({"server": name, "source": "-", "name": "-",
                                           "status": "error", "message": reason})
                continue
            try:
                server.load()
            except Exception as error:  # noqa: BLE001
                logger.error(f"媒体服务器[{name}]载入音乐库失败：{error}")
                continue
            self._sync_server(server, name, stats, snapshots, metrics)

    # ------------------------------------------------------------------
    # 歌单快照（一轮只拉一次，跨媒体服务器复用）
    # ------------------------------------------------------------------

    def _fetch_snapshots(self) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
        """把配置里的全部歌单各拉一次，成功与（沿用上次的）快照一起返回。

        单个歌单读取失败时沿用上次的完整快照：媒体服务器侧照常推送，不会因为
        平台临时抽风就把整轮同步作废。快照按配置行标签落盘，重启后仍可用。
        """
        snapshots: Dict[str, Dict[str, Any]] = {}
        errors: List[Dict[str, Any]] = []
        previous = self.get_data(SNAPSHOT_KEY) or {}
        if not isinstance(previous, dict):
            previous = {}
        for job in self._playlist_jobs():
            if job.error:
                logger.warning(f"{job.source}配置不规范，已跳过：{job.label}（{job.error}）")
                errors.append({
                    "server": "-", "source": job.source, "name": job.label,
                    "status": "error", "message": job.error,
                    "hint": self._hint_for(job.error)})
                continue
            try:
                produced = job.fetch()
            except Exception as error:  # noqa: BLE001 - 单个歌单失败不影响其它
                old = previous.get(job.label)
                if isinstance(old, dict) and old.get("items"):
                    old = dict(old)
                    old["stale"] = True
                    snapshots[job.label] = old
                    logger.warning(
                        f"{job.source}[{job.label}]获取曲目失败，沿用上次快照"
                        f"（{len(old.get('items') or [])} 组播放列表）：{error}")
                    continue
                logger.error(f"{job.source}[{job.label}]获取曲目失败：{error}")
                errors.append({
                    "server": "-", "source": job.source, "name": job.label,
                    "status": "error", "message": str(error),
                    "hint": self._hint_for(str(error))})
                continue
            snapshots[job.label] = {
                "source": job.source,
                "name": job.name,
                "users": list(job.users),
                "replace": job.replace,
                "items": [{"name": resolved_name, "tracks": self._snapshot_tracks(tracks)}
                          for resolved_name, tracks in produced],
                "time": self._now(),
                "stale": False,
            }
        self.save_data(SNAPSHOT_KEY, snapshots)
        return snapshots, errors

    @staticmethod
    def _snapshot_tracks(tracks: List[Track]) -> List[Dict[str, Any]]:
        """曲目列表转可落盘结构（多歌手与来源身份一起保留）。"""
        return [{**track.to_dict(), "artists": list(track.artists)} for track in tracks]

    @staticmethod
    def _restore_tracks(items: Any) -> List[Track]:
        """快照曲目还原成 :class:`Track`（兼容只存了 artist 文本的老快照）。"""
        tracks: List[Track] = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            artists = item.get("artists")
            if not isinstance(artists, list) or not artists:
                artists = [name for name in str(item.get("artist") or "").split("、") if name]
            try:
                duration = int(item.get("duration") or 0)
            except (TypeError, ValueError):
                duration = 0
            tracks.append(Track(
                title=str(item.get("title") or ""),
                artists=[str(name) for name in artists],
                album=str(item.get("album") or ""),
                duration=duration,
                platform=str(item.get("platform") or ""),
                source_id=str(item.get("source_id") or ""),
                album_id=str(item.get("album_id") or ""),
            ))
        return tracks

    def _sync_server(self, server: Any, server_name: str, stats: Dict[str, Any],
                     snapshots: Dict[str, Dict[str, Any]], metrics: Dict[str, Any]) -> None:
        """把本轮快照推送到一台媒体服务器（曲库索引在此建立，整台复用）。"""
        logger.info(f"开始向媒体服务器[{server_name}]同步歌单")
        index = self._build_index(server, server_name, snapshots, metrics)
        mark = time.time()
        for label, snapshot in snapshots.items():
            source = snapshot.get("source") or ""
            users = snapshot.get("users") or []
            for entry in snapshot.get("items") or []:
                try:
                    self._sync_one_playlist(server, server_name, source, users,
                                            label, snapshot, entry, index,
                                            stats, metrics)
                finally:
                    # 更新歌单时更新歌单总览：每处理完一个歌单立即落盘统计，
                    # 长轮同步中途被打断也不丢已完成部分的进度
                    stats["missing"] = len(self._round_missing)
                    self.save_data(SYNC_STATS_KEY, stats)
        metrics["push_seconds"] = round(
            (metrics.get("push_seconds") or 0.0) + (time.time() - mark), 2)
        logger.info(f"媒体服务器[{server_name}]歌单同步完成")

    def _sync_one_playlist(self, server: Any, server_name: str, source: str,
                           users: List[str], label: str, snapshot: Dict[str, Any],
                           entry: Dict[str, Any], index: Optional[LibraryIndex],
                           stats: Dict[str, Any], metrics: Dict[str, Any]) -> None:
        """推送一个歌单并记账（含播放列表总览回写）。"""
        playlist = snapshot.get("name") or entry.get("name") or ""
        tracks = self._restore_tracks(entry.get("tracks"))
        replace = bool(snapshot.get("replace"))
        if not playlist or not tracks:
            reason = "歌单名为空" if not playlist else "歌单没有曲目"
            logger.warning(f"{source}[{label}]{reason}，跳过")
            stats["playlists"].append({
                "server": server_name, "source": source, "name": label,
                "status": "error", "message": reason,
                "hint": self._hint_for(reason)})
            return
        try:
            added, missing = self._push(server, playlist, tracks, users, index,
                                        replace=replace)
        except Exception as error:  # noqa: BLE001
            logger.error(f"{source}同步播放列表[{playlist}]失败：{error}")
            stats["playlists"].append({
                "server": server_name, "source": source, "name": playlist,
                "total": len(tracks), "status": "error", "message": str(error),
                "hint": self._hint_for(str(error))})
            return
        if index is None:
            # 没走索引：每首歌一次检索（供数据页对比）
            metrics["library_requests"] += len(tracks)
        self._collect_missing(source, server_name, playlist, missing)
        stats["playlists"].append({
            "server": server_name, "source": source, "name": playlist,
            "total": len(tracks), "added": added, "missing": len(missing),
            "status": "stale" if snapshot.get("stale") else "ok",
            "message": "歌单读取失败，本次沿用上次快照" if snapshot.get("stale") else ""})
        # 更新歌单的同时把播放列表的总览（摘要）一并写回媒体服务器
        self._update_playlist_summary(server, playlist, source,
                                      len(tracks), added, len(missing), replace)

    def _update_playlist_summary(self, server: Any, playlist: str, source: str,
                                 total: int, added: int, missing: int,
                                 replace: bool = False) -> None:
        """把本轮同步结果写进媒体服务器里播放列表的总览（摘要）。

        写失败只记日志：总览是附加信息，不影响歌单与清单本身的结果。
        """
        writer = getattr(server, "update_summary", None)
        if not callable(writer):
            return
        summary = self._playlist_summary(source, playlist, total, added, missing, replace)
        try:
            writer(playlist, summary)
        except Exception as error:  # noqa: BLE001
            logger.info(f"更新播放列表[{playlist}]总览失败：{error}")

    @staticmethod
    def _hint_for(message: str) -> str:
        """把同步失败原因翻译成可操作的修复建议（数据页逐歌单展示）。"""
        text = str(message or "")
        if "推荐歌单" in text:
            return "QQ 音乐推荐接口临时不可用，本轮沿用上次快照；可在高级设置里关闭「QQ 推荐歌单同步」"
        if "登录" in text or "Cookie" in text:
            return "到配置页「网易云」重新扫码登录；公开歌单不需要登录，只有每日推荐需要"
        if "ncm-api" in text or "连接" in text or "超时" in text:
            return "点「一键自检」检查 ncm-api 地址与容器状态，确认端口映射到 1630"
        if "媒体服务器" in text or "播放列表" in text:
            return "确认媒体服务器已启用、地址与密钥正确，且音乐库可被访问"
        if "格式" in text or "平台" in text:
            return "检查配置行：直接粘贴歌单链接最省事，配置页会逐行标出不合法的行"
        if "快照" in text or "读取" in text:
            return "该平台临时不可用，本轮沿用了上次快照；可在歌单行上点「测试读取」确认"
        return ""

    def _playlist_summary(self, source: str, playlist: str, total: int,
                          added: int, missing: int, replace: bool = False) -> str:
        """播放列表总览文案：来源、同步时间与曲目统计。"""
        head = f"由「歌单同步与订阅」同步自 {source or '未知来源'} · {playlist}"
        body = (f"同步时间 {self._now()}｜歌单 {total} 首｜本次新增 {added} 首"
                + (f"｜库内缺失 {missing} 首（见插件数据页）" if missing else ""))
        if replace:
            body += "｜本列表每轮全量替换，旧曲目会被清掉"
        return f"{head}\n{body}"

    def _build_index(self, server: Any, server_name: str,
                     snapshots: Dict[str, Dict[str, Any]],
                     metrics: Dict[str, Any]) -> Optional[LibraryIndex]:
        """按媒体服务器建立曲库索引；失败或未配置时返回 None（退回逐歌检索）。"""
        if not self._library_index:
            return None
        builder = getattr(server, "build_index", None)
        if not callable(builder):
            return None
        wanted: List[Track] = []
        for snapshot in snapshots.values():
            for entry in snapshot.get("items") or []:
                wanted.extend(self._restore_tracks(entry.get("tracks")))
        index = LibraryIndex()
        try:
            info = index.build(builder, wanted=wanted)
        except Exception as error:  # noqa: BLE001 - 索引失败不影响同步，退回逐歌检索
            logger.warning(f"媒体服务器[{server_name}]曲库索引建立失败，本轮退回逐歌检索：{error}")
            metrics["used_index"] = False
            return None
        metrics["used_index"] = True
        metrics["index_entries"] = index.size
        metrics["library_requests"] += 1  # 建索引那一次全库请求
        logger.info(f"媒体服务器[{server_name}]启用曲库索引：{index.size} 首"
                    f"（{info.get('seconds')} 秒），本轮逐歌匹配不再请求媒体库")
        return index

    def _push(self, server: Any, playlist: str, tracks: List[Track],
              users: List[str], index: Optional[LibraryIndex] = None,
              replace: bool = False) -> Tuple[int, List[Track]]:
        """调用具体媒体服务器的推送实现（带上曲库索引与全量替换标记）。"""
        if isinstance(server, EmbyMusic):
            return server.push(playlist, tracks, users=users, exact_match=self._exact_match,
                               index=index, replace=replace)
        return server.push(playlist, tracks, exact_match=self._exact_match,
                           index=index, replace=replace)

    def _create_server(self, conf: Any) -> Optional[Any]:
        """按媒体服务器类型创建客户端。"""
        config = getattr(conf, "config", {}) or {}
        try:
            if conf.type == "plex":
                return PlexMusic(host=config.get("host"), token=config.get("token"))
            if conf.type == "emby":
                return EmbyMusic(host=config.get("host"), apikey=config.get("apikey"))
        except Exception as error:  # noqa: BLE001
            logger.error(f"创建媒体服务器[{conf.name}]客户端失败：{error}")
            return None
        logger.warning(f"媒体服务器[{conf.name}]类型 {conf.type} 暂不支持，跳过")
        return None

    # ------------------------------------------------------------------
    # 歌单任务构造
    # ------------------------------------------------------------------

    def _has_source(self) -> bool:
        """是否配置了至少一个歌单来源。"""
        return (bool(split_lines(self._playlists))
                or self._wy_daily_list or self._wy_daily_song
                or self._qq_recommend_enabled)

    def _playlist_jobs(self) -> List[PlaylistJob]:
        """把统一歌单列表展开成待同步任务（平台自动识别，共用一套适配器）。"""
        jobs: List[PlaylistJob] = []
        entries, errors = parse_playlists(self._playlists)
        for error in errors:
            jobs.append(PlaylistJob(
                "歌单配置", "", [], lambda: [],
                label=f"第{error['line']}行 {error['text']}", error=error["error"]))
        for item in entries:
            jobs.append(self._entry_job(item))
        if self._wy_daily_list:
            jobs.append(PlaylistJob("每日推荐歌单", "", [], self._fetch_daily_playlists))
        if self._wy_daily_song:
            jobs.append(PlaylistJob("每日推荐歌曲", "每日歌曲推荐", [],
                                    self._make_fetch("每日推荐歌曲", self._fetch_daily_songs)))
        if self._qq_recommend_enabled:
            jobs.append(PlaylistJob("QQ音乐", QQ_RECOMMEND_PLAYLIST, [],
                                    self._fetch_qq_recommend,
                                    label=QQ_RECOMMEND_LABEL, replace=True))
        return jobs

    def _entry_job(self, item: Dict[str, Any]) -> PlaylistJob:
        """一条统一歌单配置 -> 一个同步任务。"""
        platform = item["platform"]
        label = f"{platform}:{item['name'] or item['identifier']}"
        try:
            adapter = get_platform(platform, self._platform_config())
        except PlatformError as error:
            return PlaylistJob(platform_label(platform), "", [], lambda: [],
                               label=label, error=str(error))
        if not adapter.available:
            return PlaylistJob(adapter.label, "", [], lambda: [], label=label,
                               error=adapter.unavailable_reason or f"{adapter.label}缺少前置配置")
        identifier = item["identifier"]
        name = item["name"]

        def fetch() -> List[Tuple[str, List[Track]]]:
            resolved, tracks = adapter.fetch_playlist(identifier, name)
            logger.info(f"{adapter.label}歌单[{resolved}]解析到歌曲[{len(tracks)}]首")
            return [(resolved, tracks)]

        return PlaylistJob(adapter.label, name, item["users"], fetch, label=label)

    @staticmethod
    def _make_fetch(label: str, loader: Callable[[], List[Track]],
                    ) -> Callable[[], List[Tuple[str, List[Track]]]]:
        """把只返回曲目的加载函数包装成 ``[(播放列表名, 曲目), ...]``。

        播放列表名留空，表示沿用配置里写的名字；标签只用于日志定位。
        """
        def fetch() -> List[Tuple[str, List[Track]]]:
            tracks = loader()
            logger.info(f"{label}获取歌曲[{len(tracks)}]首")
            return [("", tracks)]
        return fetch

    def _fetch_daily_playlists(self) -> List[Tuple[str, List[Track]]]:
        """每日推荐歌单：网易云每天推荐多个歌单，逐个展开成播放列表。"""
        self._require_login()
        client = self._netease()
        produced: List[Tuple[str, List[Track]]] = []
        for playlist_id, name in client.daily_playlists():
            tracks = client.playlist_tracks(playlist_id)
            logger.info(f"每日推荐歌单[{name}]获取歌曲[{len(tracks)}]首")
            produced.append((name, tracks))
        return produced

    def _fetch_daily_songs(self) -> List[Track]:
        """每日推荐歌曲。"""
        self._require_login()
        return self._netease().daily_songs()

    def _fetch_qq_recommend(self) -> List[Tuple[str, List[Track]]]:
        """QQ 音乐推荐歌单：N 个歌单合并成一个固定播放列表，由全量替换推送。

        单个推荐歌单读取失败只跳过它（其余歌单照常同步）；全部失败才抛错，
        让 ``_fetch_snapshots()`` 沿用上一轮快照，避免接口抽风清空播放列表。
        """
        adapter = get_platform("qq", self._platform_config())
        items = adapter.recommend_playlists(self._qq_recommend_count)
        if not items:
            raise PlatformError("QQ 音乐推荐歌单返回为空（可能是接口临时不可用）")
        merged: List[Track] = []
        seen = set()
        failed = 0
        for identifier, title in items:
            try:
                _, tracks = adapter.fetch_playlist(identifier, title)
            except Exception as error:  # noqa: BLE001 - 单个推荐歌单失败不影响其它
                failed += 1
                logger.warning(f"QQ音乐推荐歌单[{title}]读取失败，跳过：{error}")
                continue
            for track in tracks[: self._qq_recommend_track_limit]:
                if not track.title:
                    continue
                key = (compact_text(track.title), compact_text(track.artist),
                       compact_text(track.album))
                if key in seen:
                    continue
                seen.add(key)
                merged.append(track)
            logger.info(f"QQ音乐推荐歌单[{title}]取到 {len(tracks)} 首，"
                        f"每单最多合并 {self._qq_recommend_track_limit} 首")
        if not merged:
            raise PlatformError(
                f"QQ 音乐推荐歌单全部读取失败（{failed} 个），本轮沿用上次快照")
        logger.info(f"QQ音乐推荐歌单合并完成：{len(items)} 个歌单 → "
                    f"播放列表「{QQ_RECOMMEND_PLAYLIST}」{len(merged)} 首")
        return [(QQ_RECOMMEND_PLAYLIST, merged)]

    def _require_login(self) -> None:
        """每日推荐需要登录态；失效时给出可操作的提示。"""
        nickname = self._netease().login_status()
        if not nickname:
            self._username = None
            raise NeteaseError(
                "网易云未登录或 Cookie 已失效，请在插件配置页重新登录后再同步每日推荐")
        self._username = nickname

    # ------------------------------------------------------------------
    # 缺失曲目
    # ------------------------------------------------------------------

    def _collect_missing(self, source: str, server: str, playlist: str,
                         missing: List[Track]) -> None:
        """登记本轮库内缺失的曲目（只收集，不订阅）。

        同一首歌常同时躺在多个歌单里，先按「歌手 + 歌名」跨歌单去重，
        清单里只留一条并累加命中次数。
        """
        for track in missing or []:
            if not track.title:
                continue
            key = pending_key(track.title, track.artist)
            exist = self._round_missing.get(key)
            if exist:
                exist["hits"] = int(exist.get("hits") or 1) + 1
                continue
            self._round_missing[key] = {
                "key": key,
                "title": track.title,
                "artist": track.artist,
                "album": track.album,
                "duration": track.duration,
                "duration_text": format_duration(track.duration),
                "source": source,
                "server": server,
                "playlist": playlist,
                # 来源平台身份：直接来自抓取的 Track，用于构造「来源链接」
                "platform": track.platform,
                "source_id": track.source_id,
                "album_id": track.album_id,
                "hits": 1,
            }

    def _flush_missing(self) -> int:
        """所有歌单推完后，把本轮缺失曲目合并进待订阅清单。"""
        collected = list(self._round_missing.values())
        self._round_missing = {}
        if not collected:
            return 0
        added = self._store().merge(collected, self._now())
        logger.info(
            f"全部歌单推送完成：本轮库内缺失 {len(collected)} 首"
            f"（按「歌名 + 歌手」跨歌单去重，清单新增 {added} 条），"
            "可在插件数据页勾选后推送订阅")
        return len(collected)
