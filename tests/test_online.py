"""联网集成测试。

默认跳过（需要外网 + 会被上游站点限流）。
跑法：`.venv/bin/python tests/test_online.py` 或 `PL_ONLINE_TESTS=1 pytest`

断言的是**数据可信度**而不是具体数值：
- 返回的必须是真实球员名（不是 "未知"）
- source 必须是 official
- 助攻榜必须显式抛错，不返回假数据
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from premierleague import api  # noqa: E402
from premierleague.client import FetchError  # noqa: E402
from premierleague.transfers import fetch_transfers  # noqa: E402

RUN = os.environ.get("PL_ONLINE_TESTS") == "1"


def test_top_scorers_are_real():
    blocks = api.top_scorers(limit=10)
    assert len(blocks) == 10
    for b in blocks:
        assert b.name and b.name != "未知", f"球员名为空: {b}"
        assert b.team, f"球队为空: {b}"
        assert b.value > 0
        assert b.source == "official"


def test_season_resolution():
    seasons = api.list_seasons()
    assert len(seasons) > 3
    ids = {s["id"] for s in seasons}
    assert 719 in ids, "2024/25 赛季 ID 应存在"


def test_assists_raises_instead_of_faking():
    try:
        api.top_assists(limit=5)
    except FetchError as exc:
        assert exc.kind == "empty"
        assert "未提供" in str(exc) or "无数据" in str(exc)
    else:
        # 若官方接口将来提供了助攻数据，这里断言它也必须标注 official
        blocks = api.top_assists(limit=5)
        assert all(b.source == "official" for b in blocks)


def test_transfers_parse():
    ts = fetch_transfers()
    assert len(ts) > 50, f"转会记录过少，解析可能失败: {len(ts)}"
    for t in ts[:20]:
        assert t.player.strip(), "球员名为空"
        assert t.transfer_type in ("In", "Out", "Unknown")
        assert t.from_club or t.to_club


def test_player_lookup():
    players = api.all_players()
    assert len(players) > 500
    names = {p["name"] for p in players}
    assert "Erling Haaland" in names, f"未找到 Haaland，前几个名字: {sorted(names)[:5]}"


def _run_all():
    if not RUN:
        print("跳过联网测试（设置 PL_ONLINE_TESTS=1 开启）")
        return 0
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = []
    for fn in fns:
        try:
            fn()
            print(f"  ok   {fn.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed.append((fn.__name__, exc))
            print(f"  FAIL {fn.__name__}: {exc}")
    print(f"\n{len(fns) - len(failed)}/{len(fns)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_run_all())
