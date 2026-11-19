"""Emby 音乐库：曲目检索与播放列表同步。

宿主 V3 的 ``app.modules.emby.Emby`` 只提供连接与基础请求能力，音乐库、
播放列表相关的接口沿用其 HTTP 约定自行封装（接口路径与历史实现一致）。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple, Union

from app.modules.emby import Emby
from app.schemas import MediaServerLibrary
from app.sdk.config import settings
from app.sdk.logging import logger
from app.sdk.network import RequestUtils

from .index import IndexEntry
from .track import Track, compact_text


class EmbyMusic(Emby):
    """Emby 音乐库操作。"""

    def __init__(self, host: str = None, apikey: str = None, **kwargs) -> None:
        Emby.__init__(self, host=host, apikey=apikey)
        self.default_user = self.get_default_user(settings.SUPERUSER)
        self.music_libraries: List[MediaServerLibrary] = []
        self.music_playlists: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------
    # 连接与媒体库
    # ------------------------------------------------------------------

    @property
    def ready(self) -> bool:
        """是否具备可用连接信息。"""
        return bool(self._host and self._apikey)

    def get_default_user(self, user_name: str = None) -> Optional[Union[str, int]]:
        """取管理员用户名（优先匹配配置的超级用户）。"""
        if not self._host or not self._apikey:
            return None
        try:
            response = RequestUtils().get_res(f"{self._host}Users?api_key={self._apikey}")
            users = response.json() if response else None
        except Exception as error:  # noqa: BLE001
            logger.error(f"连接 Emby Users 出错：{error}")
            return None
        if not users:
            logger.error("Emby Users 未获取到返回数据")
            return None
        if user_name:
            for user in users:
                if user.get("Name") == user_name:
                    return user.get("Name")
        for user in users:
            if (user.get("Policy") or {}).get("IsAdministrator"):
                return user.get("Name")
        return None

    def load(self) -> None:
        """载入音乐媒体库与播放列表清单。"""
        self.music_libraries = []
        self.music_playlists = []
        if not self._host or not self._apikey:
            return
        url = f"{self._host}emby/Users/{self.user}/Views?api_key={self._apikey}"
        try:
            response = RequestUtils().get_res(url)
            views = (response.json().get("Items") or []) if response else []
        except Exception as error:  # noqa: BLE001
            logger.error(f"Emby获取媒体库列表出错：{error}")
            return
        for library in views:
            collection = library.get("CollectionType")
            if collection == "music":
                self.music_libraries.append(MediaServerLibrary(
                    server="emby", id=library.get("Id"), name=library.get("Name"),
                    path=library.get("Path"), type=collection))
            elif collection == "playlists":
                try:
                    response = self.get_data(
                        f"{self._host}emby/Users/{self.user}/Items"
                        f"?ParentId={library.get('Id')}&api_key={self._apikey}")
                    self.music_playlists += (response.json().get("Items") or [])
                except Exception as error:  # noqa: BLE001
                    logger.error(f"Emby获取播放列表失败：{error}")

    # ------------------------------------------------------------------
    # 播放列表
    # ------------------------------------------------------------------

    def _playlist_id(self, title: str) -> str:
        """按名称取播放列表 ID，不存在返回空串。"""
        for item in self.music_playlists:
            if item.get("Name") == title:
                return item.get("Id") or ""
        return ""

    def playlist_items(self, playlist_title: str) -> Tuple[str, List[str], List[str]]:
        """播放列表的 ``(id, 曲目 id 列表, 曲目名列表)``。"""
        playlist_id = self._playlist_id(playlist_title)
        if not playlist_id:
            return "", [], []
        url = (f"{self._host}emby/Users/{self.user}/Items"
               f"?ParentId={playlist_id}&api_key={self._apikey}")
        try:
            response = self.get_data(url)
            items = response.json().get("Items") or []
        except Exception as error:  # noqa: BLE001
            logger.error(f"Emby获取播放列表[{playlist_title}]失败：{error}")
            return playlist_id, [], []
        audios = [item for item in items if item.get("Type") == "Audio"]
        return (
            playlist_id,
            [item.get("Id") for item in audios],
            [item.get("Name") for item in audios],
        )

    def push(self, playlist_title: str, tracks: List[Track], users: Optional[List[str]] = None,
             exact_match: bool = True, index: Any = None,
             replace: bool = False) -> Tuple[int, List[Track]]:
        """把曲目推送进播放列表，返回 ``(新增条数, 库内缺失的曲目)``。

        Emby 的播放列表按用户隔离：``users`` 的第一位用于检索与创建，
        其余用户直接复用已解析出的曲目 ID 追加，避免重复搜索。

        :param index: 可选的曲库索引（:class:`~music.index.LibraryIndex`）；
            带上后逐曲匹配在本地完成，不再向媒体库发检索请求。
        :param replace: 全量替换：先删掉每个用户下的同名播放列表再重建；
            删除失败会降级为只增不减。
        """
        if not tracks:
            return 0, []
        if not self.ready:
            raise RuntimeError("Emby 未连接（缺少地址或密钥）")
        targets = [name for name in (users or [self.default_user]) if name]
        if not targets:
            raise RuntimeError("Emby 未找到可用用户")
        self.user = self.get_user(targets[0])
        self.load()
        playlist_id, existing_ids, existing_names = self.playlist_items(playlist_title)
        known = set() if replace else set(existing_names)
        found_ids: List[str] = []
        missing: List[Track] = []
        for track in tracks:
            if not track.title or track.title in known:
                continue
            ids, _ = self._locate(track, exact_match, index)
            if ids:
                found_ids.append(ids[0])
            else:
                missing.append(track)
        if found_ids:
            # 全量替换：确认本轮确实匹配到了曲目才删旧列表，删除失败则降级为追加
            if playlist_id and replace and self.delete_playlist(playlist_id):
                playlist_id, existing_ids = "", []
            if playlist_id:
                self.add_items(playlist_id, [i for i in found_ids if i not in existing_ids])
            else:
                self.create_playlist(playlist_title, found_ids)
        # 其余用户的同名播放列表直接复用解析结果
        for user in targets[1:]:
            try:
                self.user = self.get_user(user)
                self.load()
                other_id, other_ids, _ = self.playlist_items(playlist_title)
                if other_id and replace and self.delete_playlist(other_id):
                    other_id, other_ids = "", []
                if other_id:
                    self.add_items(other_id, [i for i in found_ids if i not in other_ids], user)
                else:
                    self.create_playlist(playlist_title, found_ids, user)
            except Exception as error:  # noqa: BLE001 - 单个用户失败不影响主流程
                logger.error(f"Emby为用户[{user}]同步播放列表[{playlist_title}]失败：{error}")
        return len(found_ids), missing

    def delete_playlist(self, playlist_id: str) -> bool:
        """删除播放列表（全量替换用）。

        Emby 的删除端点是 ``POST /emby/Items/{Id}/Delete``，复用宿主的
        ``post_data``，不引入 DELETE 请求依赖；删除失败时上层降级为只增不减。
        """
        if not playlist_id:
            return False
        url = f"{self._host}emby/Items/{playlist_id}/Delete?api_key={self._apikey}"
        try:
            response = self.post_data(url, headers={"Content-Type": "application/json"})
            if response is not None and getattr(response, "status_code", 0) in (200, 204):
                logger.info(f"Emby全量替换：已删除旧播放列表[{playlist_id}]")
                return True
            logger.error(f"Emby全量替换：删除旧播放列表[{playlist_id}]失败，"
                         f"本轮降级为只增不减")
        except Exception as error:  # noqa: BLE001 - 删除失败降级为追加
            logger.error(f"Emby全量替换：删除旧播放列表[{playlist_id}]失败：{error}")
        return False

    def create_playlist(self, name: str, ids: List[str], user: str = settings.SUPERUSER) -> bool:
        """创建播放列表。"""
        if not ids:
            logger.info(f"Emby歌单[{name}]没有可写入的曲目，跳过创建")
            return False
        url = (f"{self._host}emby/Playlists?api_key={self._apikey}"
               f"&userId={self.user}&Name={name}&Ids={','.join(ids)}")
        try:
            response = self.post_data(url, headers={"Content-Type": "application/json"})
            if response is not None and response.status_code == 200:
                logger.info(f"Emby为用户[{user}]创建歌单[{name}]成功")
                return True
            logger.error(f"Emby为用户[{user}]创建歌单[{name}]失败")
        except Exception as error:  # noqa: BLE001
            logger.error(f"Emby为用户[{user}]创建歌单[{name}]失败：{error}")
        return False

    def add_items(self, playlist_id: str, ids: List[str],
                  user: str = settings.SUPERUSER) -> bool:
        """向已有播放列表追加曲目。"""
        if not ids:
            return False
        url = (f"{self._host}emby/Playlists/{playlist_id}/Items?api_key={self._apikey}"
               f"&userId={self.user}&Ids={','.join(ids)}")
        try:
            response = self.post_data(url, headers={"Content-Type": "application/json"})
            if response is not None and response.status_code == 200:
                logger.info(f"Emby为用户[{user}]的歌单追加歌曲成功，共 {len(ids)} 首")
                return True
            logger.error(f"Emby为用户[{user}]的歌单追加歌曲失败")
        except Exception as error:  # noqa: BLE001
            logger.error(f"Emby追加歌曲失败：{error}")
        return False

    # ------------------------------------------------------------------
    # 曲目检索
    # ------------------------------------------------------------------

    def search(self, track: Track, exact_match: bool = True) -> Tuple[List[str], List[str]]:
        """在库中搜索一首歌，返回 ``(id 列表, 名称列表)``（最多各一条）。

        匹配规则（v2.5.0 起）：歌名命中后，「歌名 + 专辑名」或「歌名 + 歌手」
        命中即算匹配——专辑命中优先；关闭精确匹配时只按歌名匹配。
        """
        if not track.title:
            return [], []
        url = (f"{self._host}emby/Users/{self.user}/Items"
               f"?Recursive=true&SearchTerm={track.title}&api_key={self._apikey}")
        try:
            response = self.get_data(url)
            payload = response.json()
        except Exception as error:  # noqa: BLE001
            logger.error(f"Emby搜索曲目[{track.title}]失败：{error}")
            return [], []
        if not payload.get("TotalRecordCount"):
            return [], []
        audios = [item for item in (payload.get("Items") or [])
                  if item.get("Type") == "Audio"]
        if not audios:
            return [], []
        if exact_match:
            album_hit = [item for item in audios
                         if track.album and self._match_album(item, track.album)]
            artist_hit = [item for item in audios
                          if track.artists and self._match_artist(item, track.artists)]
            audios = album_hit or artist_hit
            if not audios:
                return [], []
        item = audios[0]
        return [item.get("Id")], [item.get("Name")]

    @staticmethod
    def _match_artist(item: Dict[str, Any], artists: List[str]) -> bool:
        """判断条目歌手是否命中目标歌手。"""
        if not artists:
            return True
        names = item.get("Artists") or []
        if set(names) & set(artists):
            return True
        joined = " ".join(names)
        return any(artist and artist in joined for artist in artists)

    @staticmethod
    def _match_album(item: Dict[str, Any], album: str) -> bool:
        """判断条目所属专辑是否命中目标专辑。"""
        if not album:
            return False
        name = str(item.get("Album") or "").strip()
        if not name:
            return False
        return album == name or album in name or name in album

    # ------------------------------------------------------------------
    # 播放列表总览（概览）
    # ------------------------------------------------------------------

    def update_summary(self, playlist_title: str, summary: str) -> bool:
        """回写播放列表的总览（Emby 播放列表详情里的「概览」一栏）。

        尽力而为：Emby 的元数据编辑接口各版本略有差异，写失败只记日志，
        不影响歌单同步结果。播放列表不存在时返回 False。
        """
        if not playlist_title or not (summary or "").strip():
            return False
        try:
            playlist_id, _, _ = self.playlist_items(playlist_title)
        except Exception as error:  # noqa: BLE001
            logger.info(f"Emby读取播放列表[{playlist_title}]失败，无法更新总览：{error}")
            return False
        if not playlist_id:
            return False
        url = f"{self._host}emby/Items/{playlist_id}?api_key={self._apikey}"
        try:
            response = self.post_data(
                url, json={"Id": playlist_id, "Overview": summary},
                headers={"Content-Type": "application/json"})
            ok = response is not None and getattr(response, "status_code", 0) in (200, 204)
            if not ok:
                logger.info(f"Emby更新播放列表[{playlist_title}]总览未成功（已忽略）")
            return ok
        except Exception as error:  # noqa: BLE001 - 总览写失败不影响同步
            logger.info(f"Emby更新播放列表[{playlist_title}]总览失败：{error}")
            return False

    # ------------------------------------------------------------------
    # 曲库索引（一轮一次全库拉取，替代逐歌检索）
    # ------------------------------------------------------------------

    #: 全库分页拉取的单页条数与总条数兜底上限
    _INDEX_PAGE = 500
    _INDEX_MAX = 100000

    def build_index(self) -> List[IndexEntry]:
        """分页拉一次全库音频曲目，建立索引条目列表。"""
        if not self.ready:
            raise RuntimeError("Emby 未连接（缺少地址或密钥）")
        entries: List[IndexEntry] = []
        start = 0
        while len(entries) < self._INDEX_MAX:
            url = (
                f"{self._host}emby/Users/{self.user}/Items"
                f"?Recursive=true&IncludeItemTypes=Audio"
                f"&Fields=Artists,Album,AlbumArtist"
                f"&StartIndex={start}&Limit={self._INDEX_PAGE}&api_key={self._apikey}"
            )
            try:
                response = self.get_data(url)
                payload = response.json()
            except Exception as error:  # noqa: BLE001
                raise RuntimeError(f"Emby拉取全库曲目失败：{error}") from error
            items = payload.get("Items") or []
            for item in items:
                if item.get("Type") == "Audio":
                    entries.append(self._index_entry(item))
            if not items or len(entries) >= int(payload.get("TotalRecordCount") or 0):
                break
            start += self._INDEX_PAGE
        if not entries:
            raise RuntimeError("Emby音乐库为空或未取到曲目")
        return entries

    @staticmethod
    def _index_entry(item: Dict[str, Any]) -> IndexEntry:
        """把一个 Emby 音频条目转成索引条目。"""
        artists = item.get("Artists") or []
        if not artists and item.get("AlbumArtist"):
            artists = [item.get("AlbumArtist")]
        return IndexEntry(
            ref=item,
            title=str(item.get("Name") or ""),
            artists=[compact_text(name) for name in artists],
            album=compact_text(item.get("Album") or ""),
            bitrate=0,
        )

    def _locate(self, track: Track, exact_match: bool, index: Any = None) -> Tuple[List[str], List[str]]:
        """定位一首歌在库里的条目：有索引走本地匹配，没有则实时检索。"""
        if index is None:
            return self.search(track, exact_match)
        entry = index.match(track, exact_match)
        if entry is None:
            return [], []
        key = entry.key
        return ([str(key)] if key else []), [entry.title]

    #: 兼容旧调用名
    def get_music_library(self) -> List[MediaServerLibrary]:
        self.load()
        return self.music_libraries

    def get_tracks_by_playlist(self, playlist_title: str):
        return self.playlist_items(playlist_title)

    def search_music(self, track: Any, exact_match: bool = True):
        if isinstance(track, (list, tuple)):
            track = Track(
                title=track[0] if track else "",
                artists=list(track[1]) if len(track) > 1 and track[1] else [],
                album=track[2] if len(track) > 2 else "",
            )
        return self.search(track, exact_match)

    def set_tracks_to_playlist(self, playlist_id: str, ids: str, user: str = "") -> bool:
        """兼容旧签名：``ids`` 是逗号分隔的字符串。"""
        return self.add_items(
            playlist_id, [i for i in str(ids).split(",") if i], user or self.user)
