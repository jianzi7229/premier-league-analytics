"""英超数据分析工具包。

模块划分：
- `config`  统一常量（URL、UA、超时、赛季 ID）
- `client`  网络客户端（重试、超时、错误分类）
- `api`    官方数据 API（footballapi.pulselive.com）访问层
- `transfers` Transfermarkt 转会数据抓取
- `profiles` 球员档案与静态知识库
- `report`  报告渲染

所有网络访问都必须经过 `client.fetch`，禁止在业务代码里直接 requests.get。
"""

from .config import (
    PL_COMP_ID,
    SEASON_IDS,
    USER_AGENT,
    REQUEST_TIMEOUT,
)
from .client import FetchError, fetch_json, fetch_html
from .api import (
    list_seasons,
    resolve_season,
    top_scorers,
    top_appearances,
    top_assists,
    top_goal_involvements,
    player_info,
    all_players,
    StatBlock,
    UNAVAILABLE_STATS,
)

__all__ = [
    "PL_COMP_ID",
    "SEASON_IDS",
    "USER_AGENT",
    "REQUEST_TIMEOUT",
    "FetchError",
    "fetch_json",
    "fetch_html",
    "list_seasons",
    "resolve_season",
    "top_scorers",
    "top_appearances",
    "top_assists",
    "top_goal_involvements",
    "player_info",
    "all_players",
    "StatBlock",
    "UNAVAILABLE_STATS",
]

__version__ = "2.0.0"
