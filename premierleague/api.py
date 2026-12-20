"""英超官方数据 API 访问层。

数据来源：英超官网前端使用的 Pulse Live 接口
`https://footballapi.pulselive.com/football/...`

选择官方 API 而不是解析 HTML 表格的原因：
- 旧脚本解析 `premierleague.com/stats/top/players/goals` 的 `<table id="tech_statistics_1">`，
  该页面现返回 200 但已无 `<table>` 标签（旧逻辑必然走 mock 分支）。
- 官方 API 直接返回结构化 JSON，字段稳定，且能分页取全量（275 条）而非页面上的前 N 名。

接口需要 `Origin: https://www.premierleague.com` 请求头，已在 config.HEADERS 中统一配置。

已知限制（实测，2026-12）：
- `goals` / `appearances` 两个实体有数据（275 / 562 条）。
- `assists` / `goalInvAssist` / `cleanSheet` / `minutesPlayed` 等实体返回
  `numEntries: 0`，即官方接口目前不提供。本模块**不会**用模拟数据填充它们，
  而是让调用方收到 `UNAVAILABLE_STATS` 中的说明并显式告知用户。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from . import config
from .client import FetchError, fetch_json

# 官方接口当前不提供数据的统计项
UNAVAILABLE_STATS = {
    "assists": "官方接口 assists 实体当前返回 0 条，未提供数据",
    "goalInvAssist": "官方接口 goalInvAssist 实体当前返回 0 条，未提供数据",
    "cleanSheet": "官方接口 cleanSheet 实体当前返回 0 条，未提供数据",
    "minutesPlayed": "官方接口 minutesPlayed 实体当前返回 0 条，未提供数据",
}


@dataclass
class StatBlock:
    """一条统计记录。

    `source` 恒为 "official"；任何降级数据必须用 source="mock"，不得混淆。
    """

    rank: int
    name: str
    team: str
    value: float
    label: str
    source: str = "official"
    extra: Dict[str, Any] = field(default_factory=dict)

    def as_row(self) -> str:
        return f"{self.rank:>3}. {self.name:<24} {self.team:<22} {self.value:>6.0f}"


def _url(path: str, **params: Any) -> str:
    from urllib.parse import urlencode

    clean = {k: v for k, v in params.items() if v is not None}
    return f"{config.API_BASE}/{path}?{urlencode(clean)}"


def list_seasons(comp_id: int = config.PL_COMP_ID, page_size: int = 50) -> List[Dict[str, Any]]:
    """返回可用赛季列表，形如 [{"id": 777, "label": "2025/26"}, ...]。"""
    data = fetch_json(_url(f"competitions/{comp_id}/compseasons", page=0, pageSize=page_size))
    content = data.get("content") or []
    return [{"id": int(x["id"]), "label": x.get("label", "")} for x in content]


def resolve_season(season: Any) -> int:
    """把 "2025/26" 或 777 解析成赛季 ID。"""
    if isinstance(season, int):
        return season
    key = str(season)
    if key in config.SEASON_IDS:
        return config.SEASON_IDS[key]
    for s in list_seasons():
        if s["label"] == key:
            return s["id"]
    raise FetchError(f"未知赛季: {season}", kind="parse")


def _player_index(season_id: int) -> Dict[int, Dict[str, Any]]:
    """建立 playerId -> {name, team, position, age} 索引。

    统计榜接口的 `owner` 段里**没有球队字段**，球队要从 players 列表端点 join 进来。
    """
    index: Dict[int, Dict[str, Any]] = {}
    page = 0
    while True:
        data = fetch_json(
            _url("players", comp=config.PL_COMP_ID, compSeasons=season_id, page=page, pageSize=100)
        )
        content = data.get("content") or []
        for item in content:
            info = item.get("info") or {}
            # 注意：姓名在**顶层** `name` 字段，不在 `info` 里（旧版解析曾误读 info.name）
            name = item.get("name") or info.get("name") or {}
            display = name.get("display") or " ".join(
                part for part in (name.get("first"), name.get("last")) if part
            )
            current = item.get("currentTeam") or {}
            club = current.get("club") or {}
            # 转会/租借窗口内 currentTeam 可能为空，回退到 previousTeam
            previous = item.get("previousTeam") or {}
            prev_club = previous.get("club") or {}
            team = club.get("name") or current.get("shortName") or prev_club.get("name") or ""
            index[int(item.get("playerId") or 0)] = {
                "name": display,
                "team": team,
                "team_abbr": club.get("abbr") or prev_club.get("abbr") or "",
                "position": info.get("positionInfo") or info.get("position") or "",
                "nationality": (item.get("nationalTeam") or {}).get("country") or "",
                "age": item.get("age") or "",
            }
        info_page = data.get("pageInfo") or {}
        page += 1
        if not content or page >= int(info_page.get("numPages") or 1):
            break
    return index


def _ranked(entity: str, season_id: int, limit: int, comp_id: int = config.PL_COMP_ID) -> List[StatBlock]:
    url = _url(
        f"stats/ranked/players/{entity}",
        comp=comp_id,
        compSeasons=season_id,
        page=0,
        pageSize=limit,
    )
    data = fetch_json(url)
    content = ((data or {}).get("stats") or {}).get("content") or []
    if not content:
        reason = UNAVAILABLE_STATS.get(entity, f"实体 {entity} 无数据")
        raise FetchError(reason, kind="empty", url=url)

    index = _player_index(season_id)
    blocks: List[StatBlock] = []
    for item in content:
        owner = item.get("owner") or {}
        info = owner.get("info") or {}
        pid = int(owner.get("playerId") or 0)
        meta = index.get(pid, {})
        name = (owner.get("name") or {}).get("display") or meta.get("name") or "未知"
        blocks.append(
            StatBlock(
                rank=int(item.get("rank") or 0),
                name=name,
                team=meta.get("team", ""),
                value=float(item.get("value") or 0),
                label=item.get("name") or entity,
                extra={
                    "player_id": pid,
                    "position": info.get("positionInfo") or meta.get("position", ""),
                    "nationality": meta.get("nationality", ""),
                    "age": meta.get("age", ""),
                },
            )
        )
    return blocks


def top_scorers(season: Any = config.DEFAULT_SEASON, limit: int = 20) -> List[StatBlock]:
    """进球榜（官方数据）。"""
    return _ranked("goals", resolve_season(season), limit)


def top_appearances(season: Any = config.DEFAULT_SEASON, limit: int = 20) -> List[StatBlock]:
    """出场次数榜（官方数据）。"""
    return _ranked("appearances", resolve_season(season), limit)


def top_assists(season: Any = config.DEFAULT_SEASON, limit: int = 20) -> List[StatBlock]:
    """助攻榜。

    官方接口当前不提供该数据，会抛 `FetchError`（kind="empty"）。
    **不会**用模拟数据代替 —— 调用方必须显式处理。
    """
    return _ranked("assists", resolve_season(season), limit)


def top_goal_involvements(season: Any = config.DEFAULT_SEASON, limit: int = 20) -> List[StatBlock]:
    """进球+助攻榜。官方接口当前不提供，抛 `FetchError`。"""
    return _ranked("goalInvAssist", resolve_season(season), limit)


def player_info(player_id: int, season: Any = config.DEFAULT_SEASON) -> Dict[str, Any]:
    """按 playerId 查球员基础信息（姓名、球队、位置、国籍、年龄）。"""
    season_id = resolve_season(season)
    index = _player_index(season_id)
    meta = index.get(int(player_id))
    if not meta:
        raise FetchError(f"未找到球员 id={player_id}", kind="empty")
    return {"player_id": int(player_id), **meta}


def all_players(season: Any = config.DEFAULT_SEASON) -> List[Dict[str, Any]]:
    """当季全部球员基础信息。"""
    season_id = resolve_season(season)
    index = _player_index(season_id)
    return [{"player_id": pid, **meta} for pid, meta in sorted(index.items())]
