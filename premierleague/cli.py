#!/usr/bin/env python3
"""命令行入口。

用法：
    python -m premierleague.cli scorers [--season 2025/26] [--limit 20]
    python -m premierleague.cli appearances [--season 2025/26]
    python -m premierleague.cli assists        # 官方接口当前不提供，会显式说明
    python -m premierleague.cli transfers [--club Arsenal] [--type In] [--min-fee 30] [--csv out.csv]
    python -m premierleague.cli player "Erling Haaland"
    python -m premierleague.cli summary
    python -m premierleague.cli seasons
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from typing import List, Optional

from . import api, config, report
from .client import FetchError
from .profiles import get_profile
from .transfers import fetch_transfers, filter_transfers, to_records


def _out(text: str) -> None:
    print(text)


def cmd_seasons(args: argparse.Namespace) -> int:
    for s in api.list_seasons():
        _out(f"{s['id']:>6}  {s['label']}")
    return 0


def cmd_scorers(args: argparse.Namespace) -> int:
    blocks = api.top_scorers(args.season, args.limit)
    _out(report.render_table("⚽ 英超进球榜", blocks, args.season))
    return 0


def cmd_appearances(args: argparse.Namespace) -> int:
    blocks = api.top_appearances(args.season, args.limit)
    _out(report.render_table("⚽ 英超出场次数榜", blocks, args.season))
    return 0


def cmd_assists(args: argparse.Namespace) -> int:
    try:
        blocks = api.top_assists(args.season, args.limit)
    except FetchError as exc:
        _out(report.render_unavailable("⚽ 英超助攻榜", str(exc)))
        return 2
    _out(report.render_table("⚽ 英超助攻榜", blocks, args.season))
    return 0


def cmd_transfers(args: argparse.Namespace) -> int:
    transfers = fetch_transfers()
    filtered = filter_transfers(
        transfers,
        club=args.club,
        transfer_type=args.type,
        min_fee_m=args.min_fee,
    )
    _out(report.render_transfers(filtered, title=f"⚽ 英超转会表（共 {len(filtered)} 条）"))
    if args.csv:
        records = to_records(filtered)
        with open(args.csv, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(records[0].keys()) if records else [])
            writer.writeheader()
            writer.writerows(records)
        _out(f"\n已保存 {len(records)} 条到 {args.csv}")
    return 0


def cmd_player(args: argparse.Namespace) -> int:
    profile = get_profile(args.name, season=args.season)
    _out(report.render_profile(profile))
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    scorers = api.top_scorers(args.season, 10)
    appearances = api.top_appearances(args.season, 10)
    _out(report.render_summary(args.season, scorers, appearances))
    return 0


def build_parser() -> argparse.ArgumentParser:
    # 公共选项做成 parent，让 `--season` / `--limit` 在子命令前后都能用
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--season", default=config.DEFAULT_SEASON, help="赛季，如 2025/26")
    common.add_argument("--limit", type=int, default=20)

    p = argparse.ArgumentParser(prog="premierleague", description="英超数据分析工具", parents=[common])
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("seasons", help="列出可用赛季", parents=[common]).set_defaults(func=cmd_seasons)
    sub.add_parser("scorers", help="进球榜", parents=[common]).set_defaults(func=cmd_scorers)
    sub.add_parser("appearances", help="出场榜", parents=[common]).set_defaults(func=cmd_appearances)
    sub.add_parser("assists", help="助攻榜（官方接口当前不提供）", parents=[common]).set_defaults(func=cmd_assists)
    sub.add_parser("summary", help="摘要报告", parents=[common]).set_defaults(func=cmd_summary)

    t = sub.add_parser("transfers", help="转会表", parents=[common])
    t.add_argument("--club")
    t.add_argument("--type", choices=["In", "Out"])
    t.add_argument("--min-fee", type=float, dest="min_fee", help="最低转会费（百万欧）")
    t.add_argument("--csv", help="导出 CSV 路径")
    t.set_defaults(func=cmd_transfers)

    pl = sub.add_parser("player", help="球员档案", parents=[common])
    pl.add_argument("name")
    pl.set_defaults(func=cmd_player)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(message)s",
    )
    try:
        return args.func(args)
    except FetchError as exc:
        print(f"❌ 数据获取失败（{exc.kind}）: {exc}", file=sys.stderr)
        return 1
    except LookupError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
