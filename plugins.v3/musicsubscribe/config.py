"""插件配置定义（歌单同步与订阅）。

配置项分成两类：首次使用必须填的 3 项，以及放在「高级设置」里的可调项。
宿主保存配置时是前端全量回传，``normalize()`` 负责只保留已知键、做类型收敛，
并把 v2.5 及更早的三个歌单文本框一次性迁移到统一的 ``playlists`` 列表。

``playlists`` 每行一条，插件自动识别平台，用户不需要记格式：

* 直接粘贴歌单链接（网易云 / QQ音乐 / Spotify 都能认出来）；
* 或写 ``歌单ID:播放列表名``（纯数字 ID 默认按网易云处理）；
* 需要指定平台时写 ``qq:123456:名称`` / ``spotify:xxx:名称``；
* 末尾 ``:张三,李四`` 仍是 Emby 多用户隔离，可省略。

高级设置里另有「QQ 推荐歌单」三个键：开关、每轮取几个推荐歌单、每个歌单
最多取多少首，详见 ``README.md`` 4.1 节。

v2.8.0 的「推荐歌单勾选」不引入新配置键：勾选结果直接按上面的格式追加到
``playlists``，因此自检、测试读取与同步链路完全复用，详见 ``README.md`` 4.2 节。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

#: 从歌单链接里抠出数字 ID（``?id=123`` / ``/playlist/123``）
_URL_ID = re.compile(r"(?:id=|/playlist/)(\d+)", re.I)
#: Spotify 歌单 ID（字母数字混合）
_SPOTIFY_ID = re.compile(r"playlist/([A-Za-z0-9]+)", re.I)

#: 插件配置项前缀（宿主按 ``前缀 + 键名`` 存库）
CONFIG_PREFIX = "music_"

#: ncm-api 默认地址。ncm-api 容器默认端口 3000 与 MoviePilot 冲突，
#: 宿主机映射端口统一用 1630（如 ``-p 1630:3000``）。
#: 注意这只是示例地址，安装后必须改成自己机器的地址；自检接口会提示。
DEFAULT_NCM_API_URL = "http://192.168.1.100:1630"

#: 订阅人默认值（写到宿主订阅记录的 username 上，便于在订阅列表里区分来源）
DEFAULT_SUBSCRIBE_USER = "歌单订阅"

#: 订阅并发数默认 2 路
DEFAULT_SUBSCRIBE_WORKERS = 2
#: 订阅并发数上限
MAX_SUBSCRIBE_WORKERS = 8

#: 平台别名（写配置时可用，大小写不敏感）
_PLATFORM_ALIASES = {
    "netease": "netease", "163": "netease", "网易云": "netease", "wymusic": "netease",
    "qq": "qq", "qqmusic": "qq", "qq音乐": "qq",
    "spotify": "spotify", "spot": "spotify",
}
#: 已下线平台（旧配置迁移后给出明确提示，而不是含糊的「格式不对」）
_RETIRED_PLATFORMS = {"kugou", "kuwo", "migu", "酷狗", "酷我", "咪咕"}
#: 链接域名 -> 平台
_URL_PLATFORMS = (
    ("music.163.com", "netease"), ("163.com", "netease"),
    ("y.qq.com", "qq"), ("c.y.qq.com", "qq"), ("qq.com", "qq"),
    ("open.spotify.com", "spotify"),
)

#: 默认配置（必填 3 项 + 高级项）
DEFAULTS: Dict[str, Any] = {
    # --- 必填 ---
    "ncm_api_url": DEFAULT_NCM_API_URL,
    "playlists": "",
    "media_server": [],
    # --- 高级 ---
    "cron": "",
    "exact_match": True,
    "subscribe_user": DEFAULT_SUBSCRIBE_USER,
    "subscribe_workers": DEFAULT_SUBSCRIBE_WORKERS,
    "wy_daily_list": False,
    "wy_daily_song": False,
    "spotify_client_id": "",
    "spotify_client_secret": "",
    # QQ 音乐「推荐歌单」：匿名直连官方接口，合并进一个固定播放列表全量替换
    "qq_recommend_enabled": False,
    "qq_recommend_count": 3,
    "qq_recommend_track_limit": 100,
}

#: 首次使用必须填的三项（前端「基本设置」区）
REQUIRED_KEYS = ("ncm_api_url", "playlists", "media_server")

_BOOL_KEYS = ("exact_match", "wy_daily_list", "wy_daily_song", "qq_recommend_enabled")
_STR_KEYS = (
    "cron", "ncm_api_url", "playlists", "subscribe_user",
    "spotify_client_id", "spotify_client_secret",
)
_INT_KEYS: Dict[str, Tuple[int, int]] = {
    "subscribe_workers": (1, MAX_SUBSCRIBE_WORKERS),
    "qq_recommend_count": (1, 10),
    "qq_recommend_track_limit": (1, 500),
}


def defaults() -> Dict[str, Any]:
    """返回默认配置的副本（含可变对象的深拷贝）。"""
    data = dict(DEFAULTS)
    data["media_server"] = list(DEFAULTS["media_server"])
    return data


def split_lines(raw: str) -> List[str]:
    """把多行配置拆成非空行（忽略空行与 ``#`` 注释行）。"""
    lines = []
    for line in str(raw or "").replace("\r\n", "\n").split("\n"):
        line = line.strip()
        if line and not line.startswith("#"):
            lines.append(line)
    return lines


def parse_playlist_line(line: str) -> Tuple[str, str, List[str]]:
    """解析 v2.5 及更早的 ``歌单ID:播放列表名[:emby用户名]``（迁移用）。"""
    text = str(line or "").strip()
    if not text:
        return "", "", []
    if text.lower().startswith(("http://", "https://")):
        match = _URL_ID.search(text)
        if not match:
            return "", "", []
        rest = text[match.end():].lstrip(":：").strip()
        head, _, tail = rest.partition(":")
        identifier = match.group(1)
        playlist = head.strip()
        users = [name.strip() for name in tail.split(",") if name.strip()]
    else:
        parts = text.split(":")
        if len(parts) < 2:
            return "", "", []
        identifier = parts[0].strip()
        playlist = parts[1].strip()
        users = (
            [name.strip() for name in parts[2].split(",") if name.strip()]
            if len(parts) >= 3 else []
        )
    if not identifier.isdigit() or not playlist:
        return "", "", []
    return identifier, playlist, users


def parse_platform_line(line: str) -> Tuple[str, str, str, List[str]]:
    """解析 v2.5「其它平台」格式 ``平台|标识符|播放列表名[:用户]``（兼容用）。"""
    text = str(line or "").strip()
    if not text or text.startswith("#"):
        return "", "", "", []
    parts = text.split("|")
    if len(parts) < 3:
        return "", "", "", []
    platform = _PLATFORM_ALIASES.get(parts[0].strip().lower(), "")
    identifier = parts[1].strip()
    head, _, tail = parts[2].strip().partition(":")
    playlist = head.strip()
    users = [name.strip() for name in tail.split(",") if name.strip()]
    if not platform or not identifier or not playlist:
        return "", "", "", []
    return platform, identifier, playlist, users


def _platform_from_url(text: str) -> str:
    """按链接域名判断平台。"""
    low = text.lower()
    for domain, platform in _URL_PLATFORMS:
        if domain in low:
            return platform
    return ""


def _identifier_from_url(platform: str, text: str) -> str:
    """从歌单链接里抠出平台内标识符。"""
    if platform == "spotify":
        match = _SPOTIFY_ID.search(text)
        return match.group(1) if match else ""
    match = _URL_ID.search(text)
    return match.group(1) if match else ""


def parse_playlist_entry(line: str) -> Dict[str, Any]:
    """把一行统一歌单配置解析成结构化条目（自动识别平台）。

    :return: ``{platform, identifier, name, users, error}``；``error`` 为空表示可用。
    """
    text = str(line or "").strip()
    result: Dict[str, Any] = {
        "platform": "", "identifier": "", "name": "", "users": [], "error": "",
    }
    if not text:
        return result

    # 兼容 v2.5「平台|标识符|名称」写法
    if "|" in text and not text.lower().startswith(("http://", "https://")):
        if text.split("|", 1)[0].strip().lower() in _RETIRED_PLATFORMS:
            result["error"] = "该平台已下线（接口不可用），请删除本行"
            return result
        platform, identifier, name, users = parse_platform_line(text)
        if not platform:
            result["error"] = "格式不对：用「歌单链接或ID:播放列表名」，或「平台|标识符|名称」"
            return result
        if platform == "spotify" and "/" in identifier:
            match = _SPOTIFY_ID.search(identifier)
            if match:
                identifier = match.group(1)
        result.update({"platform": platform, "identifier": identifier,
                       "name": name, "users": users})
        return result

    # 显式平台前缀：qq:123456:名称
    prefix_match = re.match(r"^([A-Za-z\u4e00-\u9fff]+)\s*[:：]\s*(.+)$", text)
    platform = ""
    body = text
    if prefix_match:
        alias = prefix_match.group(1).strip().lower()
        platform = _PLATFORM_ALIASES.get(alias, "")
        if platform:
            body = prefix_match.group(2).strip()

    # 链接形式：链接后跟「:名称」或空白分隔名称
    if body.lower().startswith(("http://", "https://")):
        parts = re.split(r"\s+", body, maxsplit=1)
        url = parts[0]
        rest = (parts[1] if len(parts) > 1 else "").lstrip(":：").strip()
        if not rest:
            # 链接本身带 ":名称"（旧格式）
            match = _URL_ID.search(url)
            if match:
                rest = url[match.end():].lstrip(":：").strip()
                url = url[:match.end()]
            else:
                spotify = _SPOTIFY_ID.search(url)
                if spotify:
                    rest = url[spotify.end():].lstrip(":：").strip()
                    url = url[:spotify.end()]
        platform = platform or _platform_from_url(url)
        identifier = _identifier_from_url(platform, url) if platform else ""
        name_part = rest
    else:
        # ID:名称[:emby用户]，名称也可能用空白分隔
        if ":" in body or "：" in body:
            pieces = re.split(r"[:：]", body)
        else:
            pieces = re.split(r"\s+", body, maxsplit=1)
        identifier = (pieces[0] if pieces else "").strip()
        name_part = (pieces[1] if len(pieces) > 1 else "").strip()
        users_raw = ":".join(pieces[2:]).strip() if len(pieces) > 2 else ""
        if not platform:
            platform = "netease" if identifier.isdigit() else ""
        result["users"] = [u.strip() for u in users_raw.split(",") if u.strip()]
        name_head, _, name_tail = name_part.partition(":")
        result["name"] = name_head.strip()
        if name_tail:
            result["users"] = [u.strip() for u in name_tail.split(",") if u.strip()]
        result["platform"] = platform
        result["identifier"] = identifier
        if not platform:
            result["error"] = "认不出平台：请在开头写 qq: / spotify:，或直接粘贴歌单链接"
        elif not identifier or not result["name"]:
            result["error"] = "格式不对：应为「歌单链接或ID:播放列表名」"
        return result

    name_head, _, name_tail = name_part.partition(":")
    result["platform"] = platform
    result["identifier"] = identifier
    result["name"] = name_head.strip()
    result["users"] = [u.strip() for u in name_tail.split(",") if u.strip()]
    if not platform:
        result["error"] = "认不出这个链接属于哪个平台（目前支持网易云 / QQ音乐 / Spotify）"
    elif not identifier:
        result["error"] = "链接里没找到歌单 ID，请检查是否复制完整"
    # 名称留空是允许的：此时沿用平台返回的歌单名，用户只粘链接也能同步
    return result


def parse_playlists(raw: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """解析整个歌单列表，返回 ``(可用条目, 逐行错误)``。

    错误项形如 ``{"line": 3, "text": "...", "error": "..."}``，供配置页
    「逐行校验」与自检接口直接展示。
    """
    entries: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    # 行号按原始文本计数，注释行 / 空行也要占位，否则「第 N 行」会指错位置
    source = str(raw or "").replace("\r\n", "\n").split("\n")
    for number, raw_line in enumerate(source, start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        item = parse_playlist_entry(line)
        if item["error"]:
            errors.append({"line": number, "text": line, "error": item["error"]})
        else:
            item["line"] = number
            entries.append(item)
    return entries, errors


def _migrate(raw: Dict[str, Any]) -> str:
    """把 v2.5 的三个歌单文本框合并成统一列表（只在旧配置里没有新键时做）。"""
    lines: List[str] = []
    for key, platform in (("wymusic_paths", "netease"), ("qqmusic_paths", "qq")):
        for line in split_lines(str(raw.get(key) or "")):
            identifier, name, users = parse_playlist_line(line)
            if identifier:
                suffix = f":{','.join(users)}" if users else ""
                lines.append(f"{platform}:{identifier}:{name}{suffix}")
            else:
                lines.append(line)
    lines.extend(split_lines(str(raw.get("other_paths") or "")))
    return "\n".join(lines)


def normalize(config: Dict[str, Any] = None) -> Dict[str, Any]:
    """把宿主回传的配置收敛成插件认识的完整配置（含旧键迁移）。"""
    raw = config or {}
    data = defaults()
    for key in _BOOL_KEYS:
        value = raw.get(key)
        if value is not None:
            data[key] = bool(value)
    for key in _STR_KEYS:
        value = raw.get(key)
        if value is not None:
            data[key] = str(value) if key == "playlists" else str(value).strip()
    data["ncm_api_url"] = (data["ncm_api_url"] or "").rstrip("/")
    for key, (low, high) in _INT_KEYS.items():
        try:
            number = int(raw.get(key, data[key]))
        except (TypeError, ValueError):
            continue
        data[key] = max(low, min(high, number))
    servers = raw.get("media_server")
    if isinstance(servers, str):
        servers = [item.strip() for item in servers.split(",") if item.strip()]
    if isinstance(servers, (list, tuple)):
        data["media_server"] = [str(item).strip() for item in servers if str(item).strip()]

    # 旧版三个文本框 -> 统一列表。新界面保存过配置后 playlists 键一定存在，
    # 哪怕被清空也不会让旧歌单「复活」。
    if "playlists" not in raw:
        migrated = _migrate(raw)
        if migrated:
            data["playlists"] = migrated
    return data


def is_example_api_url(url: str) -> bool:
    """是否仍是示例地址（用于自检提示，不阻断运行）。"""
    return (url or "").strip().rstrip("/") == DEFAULT_NCM_API_URL.rstrip("/")
