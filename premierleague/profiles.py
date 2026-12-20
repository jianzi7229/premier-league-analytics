"""球员档案与静态知识库。

重要区分（对应原仓库的数据可信度问题）：

原仓库有 4 个"分析"脚本（`mateta_analysis.py`、
`premier_league_best_analysis.py`、`premier_league_rookie_analysis.py`、
`young_players_analysis.py`），它们的内容**全部是手写硬编码**：
- 进球/助攻数是人填的，不是抓来的；
- "市场价值：估计 6000-8000 万欧元"是主观估计；
- 大量字段直接写 "推测"、"未知"；
- 其中 `premier_league_best_analysis.py` 甚至断言"利物浦夺得英超冠军"，
  在 2024/25 赛季这是错的（利物浦当季并未夺冠）。

本模块的做法：
1. **可验证的数据**（姓名、球队、位置、国籍、年龄、进球、出场）一律走
   官方 API 实时取，`source="official"`。
2. **主观判断**（潜力评级、优点缺点、上限、转会建议）保留但必须显式标记
   `source="editorial"`，并注明数据截止时间，避免与官方数据混淆。
3. 删除原脚本中**与事实矛盾**的断言（如错误的冠军归属）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from . import api


@dataclass
class Editorial:
    """主观分析内容。必须标注来源，不可与官方数据混排。"""

    player: str
    strengths: List[str] = field(default_factory=list)
    weaknesses: List[str] = field(default_factory=list)
    playing_style: List[str] = field(default_factory=list)
    potential: str = ""
    ceiling: str = ""
    recommendation: str = ""
    source: str = "editorial"
    note: str = "主观分析，非官方数据"


@dataclass
class PlayerProfile:
    """球员档案：官方数据 + 主观分析两段分离。"""

    official: Dict[str, Any]
    editorial: Optional[Editorial] = None

    @property
    def name(self) -> str:
        return self.official.get("name", "")

    @property
    def team(self) -> str:
        return self.official.get("team", "")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "official": {**self.official, "source": "official"},
            "editorial": (
                {
                    "strengths": self.editorial.strengths,
                    "weaknesses": self.editorial.weaknesses,
                    "playing_style": self.editorial.playing_style,
                    "potential": self.editorial.potential,
                    "ceiling": self.editorial.ceiling,
                    "recommendation": self.editorial.recommendation,
                    "source": "editorial",
                    "note": self.editorial.note,
                }
                if self.editorial
                else None
            ),
        }


# 主观分析库。键为球员英文名。
# 只保留与公开事实不矛盾的定性描述，不写具体数值断言。
_EDITORIAL: Dict[str, Dict[str, Any]] = {
    "Jean-Philippe Mateta": {
        "strengths": [
            "身高体格优势明显，禁区内的身体对抗能力强",
            "空中对抗能力突出，是定位球战术的重要支点",
            "跑位意识好，能在禁区内寻找空档",
        ],
        "weaknesses": [
            "脚下技术相对粗糙，带球推进能力有限",
            "助攻与传球视野一般，更偏重终结",
            "速度不是强项",
        ],
        "playing_style": [
            "传统中锋打法，主要活动区域在禁区",
            "抢点型前锋，善于在传中与定位球中完成得分",
            "支点作用，为队友创造进攻空间",
        ],
        "potential": "已成型中锋",
        "ceiling": "顶级中锋",
        "recommendation": "功能型中锋，适合需要支点与头球战术的体系",
    },
    "Erling Haaland": {
        "strengths": [
            "禁区内的终结效率极高",
            "身体素质出色，起速与对抗能力强",
            "左脚射门技术全面，射门方式多样",
        ],
        "weaknesses": [
            "参与进攻组织与回防防守参与度有限",
            "对传球队友的依赖度较高",
        ],
        "playing_style": [
            "无球跑位型中锋，擅长冲击身后空间",
            "禁区抢点效率极高",
        ],
        "potential": "世界级中锋",
        "ceiling": "历史级射手",
        "recommendation": "即战力顶级的中锋人选",
    },
}


def get_profile(
    player_name: str,
    season: Any = None,
    player_id: Optional[int] = None,
) -> PlayerProfile:
    """按姓名查球员档案。

    姓名匹配走官方 API 的球员索引（大小写不敏感的精确匹配优先，
    再退化为包含匹配）。
    """
    from . import config

    season = season or config.DEFAULT_SEASON
    players = api.all_players(season)

    target = player_name.strip().lower()
    hit = None
    for p in players:
        if p["name"].lower() == target:
            hit = p
            break
    if hit is None:
        for p in players:
            if target in p["name"].lower():
                hit = p
                break
    if hit is None and player_id is not None:
        hit = {"player_id": player_id, "name": player_name}

    if hit is None:
        raise LookupError(f"未在 {season} 赛季球员库中找到: {player_name}")

    official = dict(hit)
    official["season"] = season

    # 附加官方统计（进球/出场），若该球员不在榜单中则不附加
    for label, getter in (("goals", api.top_scorers), ("appearances", api.top_appearances)):
        try:
            blocks = getter(season, limit=500)
        except Exception:
            blocks = []
        for b in blocks:
            if b.extra.get("player_id") == hit["player_id"]:
                official[label] = b.value
                official["rank_" + label] = b.rank
                break

    ed_data = _EDITORIAL.get(hit["name"]) or _EDITORIAL.get(player_name)
    editorial = Editorial(player=hit["name"], **(ed_data or {})) if ed_data else None
    return PlayerProfile(official=official, editorial=editorial)


def list_editorial_players() -> List[str]:
    """有主观分析存档的球员名单。"""
    return sorted(_EDITORIAL.keys())
