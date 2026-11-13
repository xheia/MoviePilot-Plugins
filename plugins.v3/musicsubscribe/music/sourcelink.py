"""来源链接（歌曲 / 专辑 / 歌手）构造。

「来源链接」指向曲目**最初所在的音乐平台**的详情页，而不是宿主音乐元数据
源（如 MusicBrainz）的详情页——用户点开就能回到网易云 / QQ音乐 / Spotify
上那首具体的歌。每个平台用一组 URL 模板把「平台内 ID」拼成可点击的链接。

目前只保留三家可实际取数的平台：网易云、QQ音乐、Spotify。
"""

from __future__ import annotations

from typing import Dict, Optional

#: 平台标识（与各客户端写到 :class:`~.track.Track.platform` 的值保持一致）
NETEASE = "netease"
QQ = "qq"
SPOTIFY = "spotify"

#: 平台标识 -> 中文名（详情页与日志展示用）
PLATFORM_LABELS: Dict[str, str] = {
    NETEASE: "网易云",
    QQ: "QQ音乐",
    SPOTIFY: "Spotify",
}

#: 网易云：歌曲 / 专辑详情页（网页端 hash 路由）
_NETEASE_SONG = "https://music.163.com/#/song?id={sid}"
_NETEASE_ALBUM = "https://music.163.com/#/album?id={aid}"

#: QQ音乐：歌曲 / 专辑详情页（ryqq 落地页，用 mid 跳转）
_QQ_SONG = "https://y.qq.com/n/ryqq/songDetail/{sid}"
_QQ_ALBUM = "https://y.qq.com/n/ryqq/albumDetail/{aid}"

#: Spotify：开放网页的歌曲 / 专辑详情页
_SPOTIFY_SONG = "https://open.spotify.com/track/{sid}"
_SPOTIFY_ALBUM = "https://open.spotify.com/album/{aid}"


def platform_label(platform: str) -> str:
    """平台标识 -> 中文名；未知平台原样返回。"""
    return PLATFORM_LABELS.get(platform) or (platform or "未知平台")


def _ok(value: Optional[str]) -> str:
    """把平台 ID 收敛成非空字符串；空值直接返回空串（调用方据此置灰）。"""
    return str(value or "").strip()


def song_link(platform: str, source_id: str) -> str:
    """歌曲在来源平台上的详情页链接；取不到 ID 时返回空串。"""
    sid = _ok(source_id)
    if not sid:
        return ""
    if platform == NETEASE:
        return _NETEASE_SONG.format(sid=sid)
    if platform == QQ:
        return _QQ_SONG.format(sid=sid)
    if platform == SPOTIFY:
        return _SPOTIFY_SONG.format(sid=sid)
    return ""


def album_link(platform: str, album_id: str) -> str:
    """专辑在来源平台上的详情页链接；取不到 ID 时返回空串。"""
    aid = _ok(album_id)
    if not aid:
        return ""
    if platform == NETEASE:
        return _NETEASE_ALBUM.format(aid=aid)
    if platform == QQ:
        return _QQ_ALBUM.format(aid=aid)
    if platform == SPOTIFY:
        return _SPOTIFY_ALBUM.format(aid=aid)
    return ""


def artist_link(platform: str, artist: str) -> str:
    """歌手在来源平台上的检索页（多数平台没有稳定的歌手主页，统一走搜索）。"""
    name = (artist or "").strip()
    if not name:
        return ""
    if platform == NETEASE:
        return f"https://music.163.com/#/search/m/?s={name}"
    if platform == QQ:
        return f"https://y.qq.com/n/ryqq/search?w={name}"
    if platform == SPOTIFY:
        # Spotify 的歌手主页需要 artist ID；没有时回退到关键词搜索
        return f"https://open.spotify.com/search/{name}"
    return ""


def source_links(platform: str, source_id: str, album_id: str, artist: str = "") -> Dict[str, str]:
    """一次性返回歌曲 / 专辑 / 歌手三个来源链接。

    :return: ``{"song": ..., "album": ..., "artist": ...}``，取不到的维度为空串。
    """
    return {
        "song": song_link(platform, source_id),
        "album": album_link(platform, album_id),
        "artist": artist_link(platform, artist),
    }
