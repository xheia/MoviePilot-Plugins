"""媒体库服务器刷新（MoviePilot V3）。

V3 专用实现。Plex 刷新改为直接走媒体服务器 HTTP API
``/library/sections/{key}/refresh?path=...``，不再触发 Plex Media Scanner
的 ``--scan`` / ``--refresh`` 命令行操作，避免服务端反复打印
"The '--scan' operation is deprecated ..." 一类告警。
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote_plus

from app.plugins import _PluginBase
from app.schemas import RefreshMediaItem
from app.schemas.types import EventType
from app.sdk.events import eventmanager
from app.sdk.logging import logger
from app.sdk.services import MediaServerHelper


class MediaServerRefresh(_PluginBase):
    """入库完成后按配置刷新 Emby / Jellyfin / Plex 的海报墙。"""

    plugin_name = "媒体库服务器刷新 V3"
    plugin_desc = "入库后自动刷新媒体服务器；Plex 使用 HTTP API 局部刷新，不再调用已废弃的 Scanner CLI。"
    plugin_icon = "refresh2.png"
    plugin_version = "1.0.0"
    plugin_author = "xheia"
    author_url = "https://github.com/xheia"
    plugin_config_prefix = "mediaserverrefresh_"
    plugin_order = 14
    auth_level = 1

    # 配置项：Plex 刷新方式
    MODE_PATH = "path"
    MODE_ROOT = "root"
    MODE_HOST = "host"
    MODE_ITEMS = [
        {"title": "按路径局部刷新（HTTP API，推荐）", "value": MODE_PATH},
        {"title": "整库刷新（HTTP API）", "value": MODE_ROOT},
        {"title": "使用宿主刷新接口", "value": MODE_HOST},
    ]

    _enabled = False
    _delay = 0.0
    _cooldown = 0.0
    _mediaservers: List[str] = []
    _plex_mode = MODE_PATH

    # 延迟防抖：同一批入库事件合并后只刷新一次
    _in_delay = False
    _pending_items: List[RefreshMediaItem] = []
    _end_time = 0.0
    _lock = threading.Lock()
    _last_refresh: Dict[Tuple[str, str, str], float] = {}

    def init_plugin(self, config: dict = None) -> None:
        """载入插件配置。"""
        config = config or {}
        self._enabled = bool(config.get("enabled"))
        try:
            self._delay = max(0.0, float(config.get("delay") or 0))
        except (TypeError, ValueError):
            self._delay = 0.0
        try:
            self._cooldown = max(0.0, float(config.get("cooldown") or 0))
        except (TypeError, ValueError):
            self._cooldown = 0.0
        self._mediaservers = list(config.get("mediaservers") or [])
        self._plex_mode = config.get("plex_mode") or self.MODE_PATH
        if self._plex_mode not in {self.MODE_PATH, self.MODE_ROOT, self.MODE_HOST}:
            self._plex_mode = self.MODE_PATH
        with self._lock:
            self._in_delay = False
            self._pending_items = []
            self._end_time = 0.0
            self._last_refresh = {}

    def get_state(self) -> bool:
        return self._enabled

    @staticmethod
    def get_command() -> List[Dict[str, Any]]:
        return []

    def get_api(self) -> List[Dict[str, Any]]:
        return []

    def get_form(self) -> Tuple[List[dict], Dict[str, Any]]:
        """拼装插件配置页面。"""
        try:
            configs = MediaServerHelper().get_configs().values()
            server_items = [{"title": config.name, "value": config.name} for config in configs]
        except Exception as exc:  # noqa: BLE001 - 配置页不应因宿主未就绪而报错
            logger.warning(f"读取媒体服务器列表失败：{exc}")
            server_items = []
        return [
            {
                'component': 'VForm',
                'content': [
                    {
                        'component': 'VRow',
                        'content': [{
                            'component': 'VCol',
                            'props': {'cols': 12, 'md': 6},
                            'content': [{
                                'component': 'VSwitch',
                                'props': {'model': 'enabled', 'label': '启用插件'}
                            }]
                        }]
                    },
                    {
                        'component': 'VRow',
                        'content': [{
                            'component': 'VCol',
                            'props': {'cols': 12},
                            'content': [{
                                'component': 'VSelect',
                                'props': {
                                    'multiple': True,
                                    'chips': True,
                                    'clearable': True,
                                    'model': 'mediaservers',
                                    'label': '媒体服务器（不选则刷新全部已启用实例）',
                                    'items': server_items,
                                }
                            }]
                        }]
                    },
                    {
                        'component': 'VRow',
                        'content': [{
                            'component': 'VCol',
                            'props': {'cols': 12, 'md': 6},
                            'content': [{
                                'component': 'VTextField',
                                'props': {
                                    'model': 'delay',
                                    'label': '延迟时间（秒）',
                                    'placeholder': '0',
                                    'hint': '同类事件在延迟窗口内合并为一次刷新',
                                }
                            }]
                        }, {
                            'component': 'VCol',
                            'props': {'cols': 12, 'md': 6},
                            'content': [{
                                'component': 'VTextField',
                                'props': {
                                    'model': 'cooldown',
                                    'label': '同一目录冷却时间（秒）',
                                    'placeholder': '0',
                                    'hint': '避免同一目录短时间重复触发 Plex 扫描',
                                }
                            }]
                        }]
                    },
                    {
                        'component': 'VRow',
                        'content': [{
                            'component': 'VCol',
                            'props': {'cols': 12},
                            'content': [{
                                'component': 'VSelect',
                                'props': {
                                    'model': 'plex_mode',
                                    'label': 'Plex 刷新方式',
                                    'items': self.MODE_ITEMS,
                                }
                            }]
                        }]
                    },
                ]
            }
        ], {
            "enabled": False,
            "mediaservers": [],
            "delay": 0,
            "cooldown": 0,
            "plex_mode": self.MODE_PATH,
        }

    def get_page(self) -> List[dict]:
        return []

    def stop_service(self) -> None:
        """停止等待中的延迟刷新。"""
        with self._lock:
            self._end_time = 0.0
            self._last_refresh = {}

    # ------------------------------------------------------------------
    # 事件处理
    # ------------------------------------------------------------------

    @staticmethod
    def _value(data: Any, key: str, default: Any = None) -> Any:
        """兼容 dict 与 V3 结构化事件负载。"""
        if isinstance(data, dict):
            return data.get(key, default)
        return getattr(data, key, default)

    @eventmanager.register(EventType.TransferComplete)
    def refresh(self, event: Any) -> None:
        """整理完成后刷新媒体库。"""
        if not self._enabled:
            return
        event_info = getattr(event, "event_data", None)
        if not event_info:
            return
        transferinfo = self._value(event_info, "transferinfo")
        if not transferinfo or self._value(transferinfo, "success", True) is False:
            return
        target = (self._value(transferinfo, "target_diritem")
                  or self._value(transferinfo, "target_item"))
        path = self._value(target, "path") if target else None
        path = path or self._value(transferinfo, "target_path")
        if not path:
            return
        try:
            target_path = Path(path)
        except TypeError:
            return
        mediainfo = self._value(event_info, "mediainfo")
        item = RefreshMediaItem(
            title=self._value(mediainfo, "title"),
            year=self._value(mediainfo, "year"),
            type=self._value(mediainfo, "type"),
            category=self._value(mediainfo, "category"),
            target_path=target_path,
        )

        services = self._active_services()
        if not services:
            return

        items = self._collect_items(item)
        if not items:
            return
        for name, service in services.items():
            instance = service.instance
            try:
                if MediaServerHelper().is_media_server("plex", service=service):
                    self._refresh_plex(name, instance, items)
                elif MediaServerHelper().is_media_server("emby", service=service):
                    if callable(getattr(instance, "refresh_library_by_items", None)):
                        instance.refresh_library_by_items(items)
                elif MediaServerHelper().is_media_server("jellyfin", service=service):
                    # Jellyfin 没有单项目刷新接口，只能整库刷新
                    if callable(getattr(instance, "refresh_root_library", None)):
                        instance.refresh_root_library()
                elif callable(getattr(instance, "refresh_library_by_items", None)):
                    instance.refresh_library_by_items(items)
                elif callable(getattr(instance, "refresh_root_library", None)):
                    instance.refresh_root_library()
                else:
                    logger.warning(f"媒体服务器 {name} 不支持刷新")
            except Exception as exc:  # noqa: BLE001 - 单个服务失败不影响其余服务
                logger.error(f"刷新媒体服务器 {name} 失败：{exc}")

    def _collect_items(self, item: RefreshMediaItem) -> List[RefreshMediaItem]:
        """按延迟窗口合并同一批入库事件。"""
        if not self._delay:
            return [item]
        with self._lock:
            self._pending_items.append(item)
            self._end_time = time.monotonic() + self._delay
            if self._in_delay:
                return []
            self._in_delay = True
        while True:
            with self._lock:
                remaining = self._end_time - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(remaining, 1.0))
        with self._lock:
            items = list(self._pending_items)
            self._pending_items = []
            self._in_delay = False
        return items

    def _active_services(self) -> Dict[str, Any]:
        """取得已启用且可连接的媒体服务器实例。"""
        helper = MediaServerHelper()
        try:
            services = helper.get_services(name_filters=self._mediaservers or None)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"获取媒体服务器实例失败：{exc}")
            return {}
        active = {}
        for name, service in services.items():
            instance = getattr(service, "instance", None)
            if not instance:
                continue
            try:
                if callable(getattr(instance, "is_inactive", None)) and instance.is_inactive():
                    reconnect = getattr(instance, "reconnect", None)
                    if callable(reconnect):
                        reconnect()
                    if instance.is_inactive():
                        logger.warning(f"媒体服务器 {name} 未连接，跳过刷新")
                        continue
            except Exception as exc:  # noqa: BLE001
                logger.warning(f"检查媒体服务器 {name} 连接状态失败：{exc}")
                continue
            active[name] = service
        return active

    # ------------------------------------------------------------------
    # Plex：仅使用 HTTP API
    # ------------------------------------------------------------------

    @staticmethod
    def _scan_path(target_path: Any) -> Optional[Path]:
        """把刷新目标归一到目录：文件取父目录，目录保持不变。"""
        try:
            path = Path(target_path)
        except (TypeError, ValueError):
            return None
        if not str(path):
            return None
        if path.suffix and not path.is_dir():
            return path.parent
        return path

    @staticmethod
    def _find_section(sections: List[Any], path: Path) -> Optional[Any]:
        """按媒体库目录归属找到对应的 Plex section。"""
        target = path.as_posix().rstrip("/")
        for section in sections or []:
            for location in getattr(section, "locations", None) or []:
                try:
                    library_path = Path(location).as_posix().rstrip("/")
                except (TypeError, ValueError):
                    continue
                if target == library_path or target.startswith(library_path + "/"):
                    return section
        return None

    def _cooldown_ready(self, key: Tuple[str, str, str]) -> bool:
        """同一服务器 + 同一目录在冷却时间内只刷新一次。"""
        if self._cooldown <= 0:
            return True
        now = time.monotonic()
        with self._lock:
            last = self._last_refresh.get(key, 0.0)
            if now - last < self._cooldown:
                return False
            self._last_refresh[key] = now
        return True

    def _refresh_plex(self, name: str, instance: Any, items: List[RefreshMediaItem]) -> None:
        """通过 Plex HTTP API 发起刷新，不使用已废弃的 Scanner CLI。"""
        if self._plex_mode == self.MODE_HOST:
            method = getattr(instance, "refresh_library_by_items", None)
            if callable(method):
                method(items)
                logger.info(f"Plex[{name}] 使用宿主接口刷新 {len(items)} 个项目")
            return

        getter = getattr(instance, "get_plex", None)
        server = getter() if callable(getter) else None
        if not server:
            # 老版本宿主没有公开连接对象时回退到宿主接口（V3 同样走 HTTP API）
            method = getattr(instance, "refresh_library_by_items", None)
            if callable(method):
                method(items)
                logger.info(f"Plex[{name}] 回退到宿主接口刷新 {len(items)} 个项目")
            return

        if self._plex_mode == self.MODE_ROOT:
            if self._cooldown_ready((name, "all", "/")):
                server.query("/library/sections/all/refresh")
                logger.info(f"Plex[{name}] 通过 HTTP API 刷新全部媒体库")
            return

        try:
            sections = list(server.library.sections())
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Plex[{name}] 读取媒体库失败，改为整库刷新：{exc}")
            sections = []

        pairs: List[Tuple[Optional[str], str]] = []
        for item in items:
            path = self._scan_path(getattr(item, "target_path", None))
            if not path:
                continue
            section = self._find_section(sections, path)
            key = str(section.key) if section else None
            pair = (key, path.as_posix())
            if pair not in pairs:
                pairs.append(pair)
        for key, path in pairs:
            section_key = key or "all"
            if not self._cooldown_ready((name, section_key, path)):
                continue
            url = (f"/library/sections/{section_key}/refresh?path={quote_plus(path)}"
                   if key else "/library/sections/all/refresh")
            server.query(url)
            logger.info(f"Plex[{name}] HTTP API 刷新：{section_key} - {path}")
