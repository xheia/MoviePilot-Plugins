"""歌单获取适配层（网易云 / QQ音乐 / Spotify）。

统一接口：``fetch_playlist(identifier, name="") -> (播放列表名, [Track, ...])``；
可选接口：``recommend_playlists(limit) -> [(标识符, 歌单名), ...]``，目前只有
QQ 音乐提供（匿名「推荐歌单」），其它平台默认返回空列表。
配置页的「歌单列表」按平台把每一行路由到这里，插件主路径与新增平台共用同一套代码。

酷狗 / 酷我 / 咪咕三家社区公开接口实测已失效（拒绝访问 / 请求非法 / 返回 HTML），
v2.6.0 起整体移除；Spotify 的凭据请求与分页在本版修正。
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple, Type

from .sourcelink import NETEASE, QQ, SPOTIFY, platform_label, source_links
from .track import Track, change_str, strip_brackets, to_seconds


class PlatformError(RuntimeError):
    """平台适配层统一异常（网络 / 解析 / 不可用都归到这里）。"""


class MusicPlatform:
    """平台适配器基类。"""

    #: 平台标识（与 :data:`~.sourcelink.PLATFORM_LABELS` 的键一致）
    name: str = ""
    #: 中文名（日志与错误提示用）
    label: str = ""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        self._config = config or {}

    @property
    def available(self) -> bool:
        """该平台在当前配置下是否具备取数的前置条件。"""
        return True

    @property
    def unavailable_reason(self) -> str:
        """不可用时给用户的说明。"""
        return ""

    def fetch_playlist(self, identifier: str, name: str = "") -> Tuple[str, List[Track]]:
        """按标识符（歌单 ID 或分享链接）取歌单。

        :return: ``(播放列表名, [Track, ...])``；失败时抛 :class:`PlatformError`。
        """
        raise NotImplementedError

    def recommend_playlists(self, limit: int = 3) -> List[Tuple[str, str]]:
        """平台提供的「推荐歌单」列表，返回 ``[(标识符, 歌单名), ...]``。

        默认返回空列表：QQ 音乐与网易云都提供推荐入口。
        """
        return []

    def recommend_playlists_detail(self, limit: int = 10
                                   ) -> Tuple[List[Dict[str, Any]], str]:
        """带封面 / 曲目数 / 链接的推荐歌单，供配置页勾选。

        返回 ``(条目列表, 提示语)``；不支持的平台返回空列表。
        """
        return [], ""

    def links(self, track: Track) -> Dict[str, str]:
        """歌曲 / 专辑 / 歌手的来源链接（见 :mod:`.sourcelink`）。"""
        return source_links(track.platform, track.source_id, track.album_id, track.artist)


# ----------------------------------------------------------------------
# 通用请求辅助（按需懒加载宿主网络模块，保持本模块在无宿主时能 import）
# ----------------------------------------------------------------------

class _HttpHelper:
    """薄封装：GET / POST，带统一的异常转译。"""

    def __init__(self, timeout: int = 15) -> None:
        self.timeout = timeout

    def _requester(self, headers: Optional[Dict[str, str]] = None) -> Any:
        from app.sdk.network import RequestUtils
        return RequestUtils(timeout=self.timeout, headers=headers or {})

    def get_json(self, url: str, params: Optional[Dict[str, Any]] = None,
                 headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        try:
            resp = self._requester(headers).get_res(url=url, params=params, headers=headers)
        except Exception as error:  # noqa: BLE001
            raise PlatformError(f"请求 {url} 失败：{error}") from error
        return _parse_json(resp, url)

    def post_form(self, url: str, data: Optional[Dict[str, Any]] = None,
                  headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """提交表单编码的 POST（OAuth token 等接口要求 application/x-www-form-urlencoded）。

        宿主的 ``RequestUtils.post_res`` 允许显式覆盖请求头，因此初始化与调用两处
        都传入同一份 headers，确保 ``Authorization`` 不会被默认值吞掉。
        """
        body = urllib.parse.urlencode(data or {}).encode("utf-8")
        hdrs = dict(headers or {})
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            resp = self._requester(hdrs).post_res(url=url, data=body, headers=hdrs)
        except Exception as error:  # noqa: BLE001
            raise PlatformError(f"请求 {url} 失败：{error}") from error
        return _parse_json(resp, url)

    def post_json(self, url: str, data: Any = None,
                  headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        if isinstance(data, (dict, list)):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        else:
            body = data
        hdrs = dict(headers or {})
        hdrs["Content-Type"] = "application/json; charset=UTF-8"
        try:
            resp = self._requester(hdrs).post_res(url=url, data=body, headers=hdrs)
        except Exception as error:  # noqa: BLE001
            raise PlatformError(f"请求 {url} 失败：{error}") from error
        return _parse_json(resp, url)


def _parse_json(resp: Any, url: str) -> Dict[str, Any]:
    if resp is None:
        raise PlatformError(f"请求 {url} 无响应")
    if resp.status_code != 200:
        raise PlatformError(f"请求 {url} 返回状态码 {resp.status_code}")
    try:
        return resp.json()
    except Exception as error:  # noqa: BLE001
        raise PlatformError(f"解析 {url} 返回内容失败：{error}") from error


# ======================================================================
# 网易云（经本地 ncm-api 转发）
# ======================================================================

class NeteaseAdapter(MusicPlatform):
    name = NETEASE
    label = "网易云"

    @property
    def available(self) -> bool:
        return bool((self._config.get("ncm_api_url") or "").strip())

    @property
    def unavailable_reason(self) -> str:
        if self.available:
            return ""
        return "未配置 ncm-api 服务地址（请在「基本设置」里填写）"

    def _client(self):
        from .netease import NeteaseClient
        return NeteaseClient(base_url=self._config.get("ncm_api_url"),
                             data_path=self._config.get("data_path"))

    def fetch_playlist(self, identifier: str, name: str = "") -> Tuple[str, List[Track]]:
        tracks = self._client().playlist_tracks(identifier)
        return (name or f"网易云歌单{identifier}"), tracks

    def recommend_playlists_detail(self, limit: int = 10
                                   ) -> Tuple[List[Dict[str, Any]], str]:
        """优先匿名推荐歌单，失败时回退每日推荐（需登录）。"""
        return self._client().recommend_playlists_detail(limit)


# ======================================================================
# QQ 音乐（公开 musicu.fcg 接口）
# ======================================================================

class QQAdapter(MusicPlatform):
    name = QQ
    label = "QQ音乐"

    def fetch_playlist(self, identifier: str, name: str = "") -> Tuple[str, List[Track]]:
        from .qqmusic import QQMusicClient
        tracks = QQMusicClient().playlist_tracks(identifier)
        return (name or f"QQ音乐歌单{identifier}"), tracks

    def recommend_playlists(self, limit: int = 3) -> List[Tuple[str, str]]:
        """QQ 音乐「推荐歌单」（匿名接口），返回 ``[(tid, 歌单名), ...]``。"""
        from .qqmusic import QQMusicClient
        return QQMusicClient().recommend_playlists(limit)

    def recommend_playlists_detail(self, limit: int = 10
                                   ) -> Tuple[List[Dict[str, Any]], str]:
        """匿名推荐歌单，带封面 / 曲目数 / 详情页链接。"""
        from .qqmusic import QQMusicClient
        return QQMusicClient().recommend_playlists_detail(limit), ""


# ======================================================================
# Spotify（Web API，需要 client_id / client_secret）
# ======================================================================

_SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
_SPOTIFY_API = "https://api.spotify.com/v1"
#: 单页 100 首，最多翻 10 页（1000 首）防止异常歌单把一轮同步拖死
_SPOTIFY_MAX_PAGES = 10


class SpotifyAdapter(MusicPlatform):
    name = SPOTIFY
    label = "Spotify"

    _token_lock = threading.Lock()
    _token_cache: Dict[str, Tuple[str, float]] = {}

    @property
    def _client_id(self) -> str:
        return (self._config.get("spotify_client_id") or "").strip()

    @property
    def _client_secret(self) -> str:
        return (self._config.get("spotify_client_secret") or "").strip()

    @property
    def available(self) -> bool:
        return bool(self._client_id and self._client_secret)

    @property
    def unavailable_reason(self) -> str:
        if self.available:
            return ""
        return "未配置 Spotify 的 Client ID / Client Secret（开发者后台申请）"

    def _token(self) -> str:
        with self._token_lock:
            cached = self._token_cache.get(self._client_id)
            if cached and cached[1] > time.time() + 30:
                return cached[0]
            helper = _HttpHelper()
            # token 端点只接受表单编码，且用 Basic 传 client_id:client_secret
            resp = helper.post_form(
                _SPOTIFY_TOKEN_URL,
                data={"grant_type": "client_credentials"},
                headers={"Authorization": "Basic "
                         + _b64(f"{self._client_id}:{self._client_secret}")},
            )
            token = resp.get("access_token") or ""
            if not token:
                raise PlatformError("获取 Spotify token 失败：返回内容缺少 access_token")
            expires = float(resp.get("expires_in") or 3600)
            self._token_cache[self._client_id] = (token, time.time() + expires)
            return token

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self._token()}"}

    @staticmethod
    def _to_track(item: Dict[str, Any]) -> Optional[Track]:
        if not isinstance(item, dict) or not (item.get("name") or "").strip():
            return None
        artists = [
            change_str(a.get("name")) for a in (item.get("artists") or [])
            if isinstance(a, dict)
        ]
        album = item.get("album") or {}
        album_name = strip_brackets(album.get("name")) if isinstance(album, dict) else ""
        return Track(
            title=strip_brackets(item.get("name")),
            artists=[a for a in artists if a],
            album=album_name,
            duration=to_seconds(item.get("duration_ms")),
            platform=SPOTIFY,
            source_id=str(item.get("id") or ""),
            album_id=str((album or {}).get("id") or ""),
        )

    def fetch_playlist(self, identifier: str, name: str = "") -> Tuple[str, List[Track]]:
        helper = _HttpHelper()
        playlist_id = _strip_spotify_id(identifier)
        headers = self._headers()
        # 歌单名在 /playlists/{id}，/tracks 端点不返回 name
        playlist_name = name
        if not playlist_name:
            meta = helper.get_json(
                f"{_SPOTIFY_API}/playlists/{playlist_id}",
                params={"fields": "name"}, headers=headers)
            playlist_name = str(meta.get("name") or f"Spotify 歌单{playlist_id}")
        out: List[Track] = []
        offset = 0
        for _ in range(_SPOTIFY_MAX_PAGES):
            data = helper.get_json(
                f"{_SPOTIFY_API}/playlists/{playlist_id}/tracks",
                params={
                    "limit": 100, "offset": offset,
                    "fields": "next,items(track(name,artists,album,duration_ms,id))",
                },
                headers=headers)
            items = data.get("items") or []
            for entry in items:
                track = self._to_track((entry or {}).get("track") or {})
                if track:
                    out.append(track)
            if not data.get("next") or not items:
                break
            offset += len(items)
        return playlist_name, out


def _b64(text: str) -> str:
    import base64
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _strip_spotify_id(value: str) -> str:
    value = (value or "").strip()
    match = re.search(r"playlist/([A-Za-z0-9]+)", value)
    return match.group(1) if match else value


# ======================================================================
# 注册表
# ======================================================================

#: 平台标识 -> 适配器类（新增平台只需在这里加一行）
PLATFORMS: Dict[str, Type[MusicPlatform]] = {
    NETEASE: NeteaseAdapter,
    QQ: QQAdapter,
    SPOTIFY: SpotifyAdapter,
}


def get_platform(name: str, config: Optional[Dict[str, Any]] = None) -> MusicPlatform:
    """按标识取一个平台适配器实例。"""
    cls = PLATFORMS.get(name)
    if cls is None:
        raise PlatformError(f"不支持的平台：{name}（目前支持 netease / qq / spotify）")
    return cls(config or {})


def list_platforms(config: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """列出全部受支持平台及其前置条件（供状态接口与自检使用）。"""
    out: List[Dict[str, Any]] = []
    for name in PLATFORMS:
        adapter = get_platform(name, config)
        out.append({
            "name": name,
            "label": platform_label(name),
            "available": adapter.available,
            "reason": adapter.unavailable_reason,
        })
    return out


__all__ = [
    "MusicPlatform", "PlatformError", "PLATFORMS",
    "get_platform", "list_platforms",
    "NeteaseAdapter", "QQAdapter", "SpotifyAdapter",
]
