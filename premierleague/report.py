"""报告渲染。

原则：任何输出都必须**标注数据来源**。
- 官方数据 → `source: official`，附赛季与抓取时间
- 主观分析 → `source: editorial`
- 不可用 → 明确写"官方接口未提供"，**不用模拟数据顶替**

原仓库的 `football_stats.py` 抓取失败时返回模拟数据，却把输出标成
"数据来源：英超官网 (模拟数据)" —— 读者仍会当成真实榜单。
本模块没有 mock 分支：拿不到数据就是拿不到。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from .api import StatBlock

SEPARATOR = "=" * 72
THIN = "-" * 72


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def render_table(title: str, blocks: Sequence[StatBlock], season: str, note: str = "") -> str:
    lines = [title, SEPARATOR]
    lines.append(f"{'排名':<6}{'球员':<24}{'球队':<22}{'数值':>8}")
    lines.append(THIN)
    for b in blocks:
        lines.append(f"{b.rank:<6}{b.name:<24}{b.team:<22}{b.value:>8.0f}")
    lines.append("")
    lines.append("数据说明：")
    lines.append("- 数据来源：英超官网官方数据接口（footballapi.pulselive.com）")
    lines.append(f"- 赛季：{season}")
    lines.append(f"- 生成时间：{_now()}")
    lines.append("- source: official")
    if note:
        lines.append(f"- {note}")
    return "\n".join(lines)


def render_unavailable(entity: str, reason: str) -> str:
    """官方接口不提供某项统计时的输出。"""
    return "\n".join(
        [
            f"{entity} 榜",
            SEPARATOR,
            "⚠️  官方数据接口当前未提供该项数据。",
            "",
            "数据说明：",
            f"- 原因：{reason}",
            "- 本工具不会用模拟数据替代官方数据。",
            "- source: unavailable",
        ]
    )


def render_transfers(
    transfers: Sequence[Any],
    title: str = "英超转会表",
    source_note: str = "Transfermarkt（数据版权归 Transfermarkt 所有，仅供个人分析使用）",
) -> str:
    lines = [title, SEPARATOR]
    lines.append(f"{'球员':<22}{'年龄':<5}{'位置':<16}{'原俱乐部':<18}-> {'新俱乐部':<18}{'转会费':<12}{'类型'}")
    lines.append(THIN)
    for t in transfers:
        lines.append(t.as_row())
    lines.append("")
    lines.append("数据说明：")
    lines.append(f"- 数据来源：{source_note}")
    lines.append(f"- 生成时间：{_now()}")
    lines.append("- source: third-party")
    return "\n".join(lines)


def render_profile(profile: Any) -> str:
    """球员档案：官方段与主观段分开呈现。"""
    o = profile.official
    lines = [f"球员档案：{o.get('name', '')}", SEPARATOR]
    lines.append("【官方数据】source: official")
    lines.append(f"- 球队：{o.get('team', '—') or '—'}")
    lines.append(f"- 位置：{o.get('position', '—') or '—'}")
    lines.append(f"- 国籍：{o.get('nationality', '—') or '—'}")
    lines.append(f"- 年龄：{o.get('age', '—') or '—'}")
    lines.append(f"- 赛季：{o.get('season', '—')}")
    if "goals" in o:
        lines.append(f"- 进球：{o['goals']:.0f}（排名 {o.get('rank_goals', '—')}）")
    if "appearances" in o:
        lines.append(f"- 出场：{o['appearances']:.0f}（排名 {o.get('rank_appearances', '—')}）")

    if profile.editorial:
        e = profile.editorial
        lines.append("")
        lines.append("【主观分析】source: editorial")
        lines.append(f"- 潜力：{e.potential}")
        lines.append(f"- 发展上限：{e.ceiling}")
        lines.append(f"- 推荐：{e.recommendation}")
        if e.strengths:
            lines.append("- 优势：")
            for s in e.strengths:
                lines.append(f"  • {s}")
        if e.weaknesses:
            lines.append("- 劣势：")
            for s in e.weaknesses:
                lines.append(f"  • {s}")
        if e.playing_style:
            lines.append("- 比赛风格：")
            for s in e.playing_style:
                lines.append(f"  • {s}")
        lines.append(f"- 说明：{e.note}")

    lines.append("")
    lines.append(f"生成时间：{_now()}")
    return "\n".join(lines)


def render_summary(season: str, scorers: Sequence[StatBlock], appearances: Sequence[StatBlock]) -> str:
    parts = [
        f"⚽ 英超赛季数据摘要（{season}）",
        SEPARATOR,
        render_table("进球榜 Top 10", scorers[:10], season),
        "",
        render_table("出场榜 Top 10", appearances[:10], season),
    ]
    return "\n".join(parts)
