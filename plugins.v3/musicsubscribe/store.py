"""库内缺失曲目的待订阅清单（插件本地数据）。

同步时媒体库里搜不到的曲目统一登记到这份清单里，跨歌单按「歌手 + 歌名」去重，
重复命中只累加次数。清单在插件数据页展示，用户逐行选择「歌曲」或「专辑」后
一次性推送订阅；订阅成功的行直接从清单移除（订阅本身去宿主的订阅列表里看），
失败的行保留并在该行标出原因，不做自动订阅。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from .music.sourcelink import source_links as _build_source_links

#: 插件数据键名
PENDING_KEY = "pending_tracks"
#: 清单条数上限，超出后丢弃最早的条目
PENDING_LIMIT = 1000

#: 订阅历史的数据键名
HISTORY_KEY = "subscribe_history"
#: 历史条数上限，超出后丢弃最早的记录
HISTORY_LIMIT = 1000
#: 订阅历史保留天数：超过这个年限、且已不在宿主订阅列表里的才清理
HISTORY_KEEP_DAYS = 90


def pending_key(title: str, artist: str = "") -> str:
    """去重键：同一首歌被多个歌单判定为缺失时只保留一条。"""
    return f"{artist or ''} {title or ''}".strip().lower()


def _source_links(item: Dict[str, Any]) -> Dict[str, str]:
    """从一条缺失曲目记录里取出平台身份，算好来源链接（歌曲 / 专辑 / 歌手）。"""
    return _build_source_links(
        item.get("platform") or "",
        item.get("source_id") or "",
        item.get("album_id") or "",
        item.get("artist") or "",
    )


class PendingStore:
    """待订阅清单的读写与状态维护。"""

    def __init__(self, get_data: Callable[[str], Any],
                 save_data: Callable[[str, Any], None]) -> None:
        self._get_data = get_data
        self._save_data = save_data

    # ------------------------------------------------------------------
    # 基础读写
    # ------------------------------------------------------------------

    def records(self) -> List[Dict[str, Any]]:
        """读取全部记录。"""
        raw = self._get_data(PENDING_KEY)
        if not isinstance(raw, list):
            return []
        return [item for item in raw if isinstance(item, dict)]

    def save(self, records: List[Dict[str, Any]]) -> None:
        """写回清单并按上限裁剪（保留最新的部分）。"""
        if len(records) > PENDING_LIMIT:
            records = records[-PENDING_LIMIT:]
        self._save_data(PENDING_KEY, records)

    @staticmethod
    def _next_seq(records: List[Dict[str, Any]]) -> int:
        """序号只增不减，保证界面上的编号稳定可引用。"""
        seq = 0
        for item in records:
            try:
                seq = max(seq, int(item.get("seq") or 0))
            except (TypeError, ValueError):
                continue
        return seq + 1

    # ------------------------------------------------------------------
    # 写入
    # ------------------------------------------------------------------

    def merge(self, collected: List[Dict[str, Any]], now: str) -> int:
        """合并一轮同步收集到的缺失曲目，返回新增条数。

        已存在的条目只累加命中次数并刷新时间，来源保留首次出现的那次。
        """
        if not collected:
            return 0
        records = self.records()
        index = {item.get("key"): item for item in records}
        seq = self._next_seq(records)
        added = 0
        for item in collected:
            title = item.get("title") or ""
            if not title:
                continue
            artist = item.get("artist") or ""
            hits = max(int(item.get("hits") or 1), 1)
            key = pending_key(title, artist)
            exist = index.get(key)
            if exist:
                exist["hits"] = int(exist.get("hits") or 1) + hits
                exist["last_time"] = now
                continue
            record = {
                "seq": seq,
                "key": key,
                "title": title,
                "artist": artist,
                "album": item.get("album") or "",
                "duration": int(item.get("duration") or 0),
                "duration_text": item.get("duration_text") or "",
                "source": item.get("source") or "",
                "server": item.get("server") or "",
                "playlist": item.get("playlist") or "",
                # 来源平台身份（netease / qq / spotify …），用于构造「来源链接」
                "platform": item.get("platform") or "",
                "source_id": str(item.get("source_id") or ""),
                "album_id": str(item.get("album_id") or ""),
                # 来源链接（歌曲 / 专辑 / 歌手）随记录一起算好，UI 直接展示，无需再查
                "links": _source_links(item),
                # 订阅粒度：有专辑名才可能按整张专辑订阅（宿主按名称搜索专辑）
                "album_subscribable": bool(item.get("album")),
                "hits": hits,
                "first_time": now,
                "last_time": now,
                # 订阅成功后该行会直接从清单移除，这里只记录最近一次失败的原因
                "subscribe_message": "",
            }
            records.append(record)
            index[key] = record
            seq += 1
            added += 1
        self.save(records)
        return added

    def apply(self, updates: List[Dict[str, Any]]) -> None:
        """把对子集的改动按 key 合并回全量清单后落盘。

        宿主 ``get_data`` 返回的是新对象，子集改动必须显式回写。
        """
        if not updates:
            return
        records = self.records()
        index = {item.get("key"): item for item in records}
        for item in updates:
            target = index.get(item.get("key"))
            if target is not None:
                target.update(item)
        self.save(records)

    def flush(self, updates: Optional[List[Dict[str, Any]]] = None,
              done_seqs: Optional[List[Any]] = None) -> None:
        """一次读-改-写完成「回写失败原因 + 移除成功行」。

        批量订阅时避免「每条一次全量写盘」：调用方在内存里攒批，这里一次性落盘。
        """
        updates = updates or []
        if not updates and not done_seqs:
            return
        records = self.records()
        if updates:
            index = {item.get("key"): item for item in records}
            for item in updates:
                target = index.get(item.get("key"))
                if target is not None:
                    target.update(item)
        if done_seqs:
            wanted = set()
            for item in done_seqs:
                try:
                    wanted.add(int(item))
                except (TypeError, ValueError):
                    continue
            records = [item for item in records
                       if int(item.get("seq") or 0) not in wanted]
        self.save(records)

    # ------------------------------------------------------------------
    # 选取与清理
    # ------------------------------------------------------------------

    def select(self, seqs: Optional[List[Any]] = None) -> List[Dict[str, Any]]:
        """按序号挑选记录；``seqs`` 为空表示全部。"""
        records = self.records()
        if not seqs:
            return records
        wanted = set()
        for item in seqs:
            try:
                wanted.add(int(item))
            except (TypeError, ValueError):
                continue
        if not wanted:
            return records
        return [item for item in records if int(item.get("seq") or 0) in wanted]

    def remove(self, seqs: Optional[List[Any]] = None) -> int:
        """删除指定序号的记录；``seqs`` 为空表示清空全部。"""
        records = self.records()
        if not seqs:
            self.save([])
            return len(records)
        wanted = set()
        for item in seqs:
            try:
                wanted.add(int(item))
            except (TypeError, ValueError):
                continue
        kept = [item for item in records if int(item.get("seq") or 0) not in wanted]
        self.save(kept)
        return len(records) - len(kept)

    def clear(self, scope: str = "all") -> int:
        """清理清单：``all`` 全部 / ``failed`` 仅订阅失败的记录。"""
        records = self.records()
        if str(scope).lower() == "failed":
            kept = [item for item in records if not (item.get("subscribe_message") or "")]
        else:
            kept = []
        self.save(kept)
        return len(records) - len(kept)

    def summary(self) -> Dict[str, int]:
        """清单概览：总条数与其中订阅失败的条数（订阅成功即移入订阅历史）。"""
        records = self.records()
        failed = len([item for item in records if (item.get("subscribe_message") or "")])
        return {
            "total": len(records),
            "failed": failed,
        }


class HistoryStore:
    """订阅历史：只记录订阅成功的条目。

    订阅成功后该行从待订阅清单移出，改在这里留档（含订阅 ID、粒度、来源身份
    与官方详情页链接），方便回看"这首是怎么订上的"以及直接点链接去核对。
    """

    def __init__(self, get_data: Callable[[str], Any],
                 save_data: Callable[[str, Any], None]) -> None:
        self._get_data = get_data
        self._save_data = save_data

    def records(self) -> List[Dict[str, Any]]:
        """读取全部历史（新的在前）。"""
        raw = self._get_data(HISTORY_KEY)
        if not isinstance(raw, list):
            return []
        items = [item for item in raw if isinstance(item, dict)]
        items.reverse()
        return items

    def _records_chronological(self) -> List[Dict[str, Any]]:
        """按写入顺序（旧的在前）读取，供追加时使用。"""
        raw = self._get_data(HISTORY_KEY)
        if not isinstance(raw, list):
            return []
        return [item for item in raw if isinstance(item, dict)]

    def save(self, records: List[Dict[str, Any]]) -> None:
        """写回历史并按上限裁剪（保留最新的部分）。"""
        if len(records) > HISTORY_LIMIT:
            records = records[-HISTORY_LIMIT:]
        self._save_data(HISTORY_KEY, records)

    def add(self, items: List[Dict[str, Any]]) -> int:
        """追加历史记录，返回写入条数。"""
        if not items:
            return 0
        records = self._records_chronological()
        seq = 0
        for item in records:
            try:
                seq = max(seq, int(item.get("seq") or 0))
            except (TypeError, ValueError):
                continue
        for item in items:
            seq += 1
            item["seq"] = seq
            records.append(item)
        self.save(records)
        return len(items)

    def clear(self) -> int:
        """清空订阅历史，返回被清掉的条数。"""
        records = self._records_chronological()
        self.save([])
        return len(records)

    def prune(self, keep_days: int = HISTORY_KEEP_DAYS,
              active_ids: Optional[set] = None) -> int:
        """清理过期历史：超过 ``keep_days`` 天、且不在 ``active_ids`` 里的才删。

        正在宿主订阅列表里的历史一律保留（用户可能还要回去点链接核对），
        因此清理前需要先查一遍宿主订阅 ID。

        :return: 被清理的条数。
        """
        records = self._records_chronological()
        if not records:
            return 0
        deadline = datetime.now() - timedelta(days=max(0, int(keep_days or 0)))
        alive = {int(item) for item in (active_ids or set()) if str(item).isdigit()}
        kept: List[Dict[str, Any]] = []
        removed = 0
        for item in records:
            sub_id = item.get("subscribe_id")
            try:
                sub_id = int(sub_id or 0)
            except (TypeError, ValueError):
                sub_id = 0
            if self._parse_time(item.get("time")) < deadline and sub_id not in alive:
                removed += 1
                continue
            kept.append(item)
        if removed:
            self.save(kept)
        return removed

    @staticmethod
    def _parse_time(value: Any) -> datetime:
        """解析历史时间；识别不出按「很久以前」处理（会被清理）。"""
        text = str(value or "").strip()
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
        return datetime.min

    def summary(self) -> Dict[str, int]:
        """历史概览：条数与按订阅粒度分类的条数。"""
        records = self.records()
        return {
            "total": len(records),
            "song": len([item for item in records if item.get("target") == "song"]),
            "album": len([item for item in records if item.get("target") == "album"]),
        }
