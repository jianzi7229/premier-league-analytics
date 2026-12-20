"""Transfermarkt 转会数据抓取。

注意事项：
1. Transfermarkt 的 HTML 结构经常变，解析器做了多级回退：
   - `div.responsive-table` 包裹的转会表（旧结构）
   - 裸 `table`（新结构）
   - 都取不到时抛 `FetchError`，**不返回空 DataFrame 冒充成功**
   （旧实现 `except: return pd.DataFrame()` 会让调用方以为"查无转会"）
2. 不在仓库里提交站点 HTML 快照（原仓库提交了 928KB 的
   `transfermarkt_sample.html`，涉及第三方版权与 robots 约束）。
   需要快照请自行用 `--save-html` 生成到 `data/cache/`，该目录已 gitignore。
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from . import config
from .client import FetchError, fetch_html

log = logging.getLogger(__name__)

_FEE_RE = re.compile(r"[-€\s]", re.I)


@dataclass
class Transfer:
    """一条转会记录。"""

    player: str
    age: str
    nationality: str
    position: str
    short_position: str
    market_value: str
    from_club: str
    to_club: str
    fee: str
    transfer_type: str  # In / Out / Unknown
    club: str
    raw: Dict[str, Any] = field(default_factory=dict)

    def as_row(self) -> str:
        def w(s: str, n: int) -> str:
            s = (s or "").strip()
            return s if len(s) <= n else s[: n - 1] + "…"

        return (
            f"{w(self.player, 20):<20}{w(self.age, 4):<5}{w(self.position, 18):<19}"
            f"{w(self.from_club, 18):<19}-> {w(self.to_club, 18):<19}{w(self.fee, 14):<15}"
            f"[{self.transfer_type}]"
        )


def _cell_text(tds: List[Any], idx: int) -> str:
    if idx < len(tds):
        return tds[idx].get_text(strip=True)
    return ""


def _nationality(td: Any) -> str:
    """国籍单元格只有国旗图片（title/alt 是国家名），没有文本。"""
    if td is None:
        return ""
    flags = [img.get("title") or img.get("alt") for img in td.find_all("img")]
    names = [f for f in flags if f]
    if not names:
        return td.get_text(strip=True)
    if len(names) == 1:
        return names[0]
    return " / ".join(names)


def _player_name(td: Any) -> str:
    """提取球员名。

    Transfermarkt 的球员单元格同时放了桌面版（`hide-for-small`）和
    移动版（`show-for-small`）两个 span，直接 get_text 会拼成
    "Bruno GuimarãesB. Guimarães"。这里优先取 title 属性 / 桌面版 span。
    """
    if td is None:
        return ""
    link = td.find("a", title=True)
    if link and link.get("title"):
        return link["title"].strip()
    desktop = td.find("span", class_="hide-for-small")
    if desktop:
        return desktop.get_text(strip=True)
    return td.get_text(strip=True)


def _parse_fee(text: str) -> str:
    """把转会费文本规整成可比较的字符串。

    Transfermarkt 的费用单元格可能含多个 span（如 "€40.00m + £10.00m"），
    直接 get_text 会把数字拆开，这里拼接所有文本片段。
    """
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def _fee_to_millions(text: str) -> Optional[float]:
    """把转会费文本转成百万欧元数值；免费/ "-" / 问号 返回 None。"""
    if not text:
        return None
    t = text.strip().lower()
    if t in {"-", "?", "free transfer", "free", "loan", "loan transfer"}:
        return None
    m = re.search(r"([\d.]+)\s*m", t)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    m = re.search(r"€\s*([\d.]+)\s*(k|m|bn)?", t)
    if m:
        try:
            val = float(m.group(1))
        except ValueError:
            return None
        unit = (m.group(2) or "").lower()
        if unit == "k":
            return val / 1000
        if unit == "bn":
            return val * 1000
        return val
    return None


def _find_club(head: Any) -> str:
    if head is None:
        return ""
    try:
        return head.get_text(strip=True)
    except Exception:
        return ""


def _parse_html(html: str) -> List[Transfer]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    blocks = soup.find_all("div", class_="responsive-table")
    transfers: List[Transfer] = []

    if not blocks:
        # 回退：新版结构可能是裸 table
        tables = soup.find_all("table")
        for table in tables:
            transfers.extend(_parse_table(table, "", html))
        if transfers:
            return transfers

    for block in blocks:
        head = block.find_previous("h2", class_="content-box-headline")
        club = _find_club(head)
        table = block.find("table")
        if not table:
            continue
        transfers.extend(_parse_table(table, club, html))

    if not transfers:
        raise FetchError(
            "未能从 Transfermarkt 页面解析出转会表（页面结构可能已变更）",
            kind="parse",
            url=config.TRANSFERMARKT_URL,
        )
    return transfers


def _parse_table(table: Any, club: str, html: str) -> List[Transfer]:
    out: List[Transfer] = []
    tbody = table.find("tbody")
    if not tbody:
        return out
    header = table.find_all("th")
    first_header = header[0].get_text(strip=True) if header else ""
    if first_header == "In":
        transfer_type = "In"
    elif first_header == "Out":
        transfer_type = "Out"
    else:
        transfer_type = "Unknown"

    for row in tbody.find_all("tr"):
        tds = row.find_all("td")
        if len(tds) < 9:
            continue
        player = _player_name(tds[0])
        if not player:
            continue
        fee_text = _parse_fee(_cell_text(tds, 8))
        moving_club = _cell_text(tds, 7)
        if transfer_type == "In":
            from_club, to_club = moving_club, club
        elif transfer_type == "Out":
            from_club, to_club = club, moving_club
        else:
            from_club, to_club = moving_club, club
        out.append(
            Transfer(
                player=player,
                age=_cell_text(tds, 1),
                nationality=_nationality(tds[2]),
                position=_cell_text(tds, 3),
                short_position=_cell_text(tds, 4),
                market_value=_cell_text(tds, 5),
                from_club=from_club,
                to_club=to_club,
                fee=fee_text,
                transfer_type=transfer_type,
                club=club,
            )
        )
    return out


def fetch_transfers(season: Optional[str] = None) -> List[Transfer]:
    """抓取英超转会列表。

    失败抛 `FetchError`，不返回空列表假装成功。
    """
    html = fetch_html(config.TRANSFERMARKT_URL)
    return _parse_html(html)


def to_records(transfers: List[Transfer]) -> List[Dict[str, Any]]:
    """转成可写 CSV 的字典列表，并附上解析出的数值化转会费。"""
    records = []
    for t in transfers:
        rec = {
            "球员": t.player,
            "年龄": t.age,
            "国籍": t.nationality,
            "位置": t.position,
            "简写位置": t.short_position,
            "身价": t.market_value,
            "原俱乐部": t.from_club,
            "新俱乐部": t.to_club,
            "转会费": t.fee,
            "转会费(百万欧)": _fee_to_millions(t.fee),
            "转会类型": t.transfer_type,
            "俱乐部": t.club,
        }
        records.append(rec)
    return records


def filter_transfers(
    transfers: List[Transfer],
    club: Optional[str] = None,
    transfer_type: Optional[str] = None,
    min_fee_m: Optional[float] = None,
) -> List[Transfer]:
    """按俱乐部 / 类型 / 最低转会费筛选。"""
    result = transfers
    if club:
        low = club.lower()
        result = [
            t for t in result
            if low in (t.club or "").lower()
            or low in (t.from_club or "").lower()
            or low in (t.to_club or "").lower()
        ]
    if transfer_type and transfer_type.lower() != "unknown":
        result = [t for t in result if (t.transfer_type or "").lower() == transfer_type.lower()]
    if min_fee_m is not None:
        kept = []
        for t in result:
            val = _fee_to_millions(t.fee)
            if val is not None and val >= min_fee_m:
                kept.append(t)
        result = kept
    return result
