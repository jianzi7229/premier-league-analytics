"""离线单元测试：不需要网络。

运行：`.venv/bin/python -m pytest tests/ -q` 或 `.venv/bin/python tests/test_offline.py`

覆盖：
- 转会费解析（€/m/k/bn/free/-）
- 球员名提取（Transfermarkt 双 span 陷阱）
- 国籍提取（只有国旗 img，没有文本）
- mock 数据**不允许**出现（回归防护）
- 报告必须标注 source
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from premierleague import report  # noqa: E402
from premierleague.api import StatBlock, UNAVAILABLE_STATS  # noqa: E402
from premierleague.client import FetchError  # noqa: E402
from premierleague.transfers import (  # noqa: E402
    _fee_to_millions,
    _nationality,
    _parse_fee,
    _player_name,
    filter_transfers,
    to_records,
    Transfer,
)


class FakeTag:
    """极简标签替身，供 _player_name / _nationality 测试用。"""

    def __init__(self, text="", attrs=None, children=(), tag=None):
        self._text = text
        self.attrs = attrs or {}
        self._children = list(children)
        self.tag = tag

    def get(self, key, default=None):
        return self.attrs.get(key, default)

    def get_text(self, strip=False):
        return self._text.strip() if strip else self._text

    def find(self, name=None, class_=None, **kwargs):
        for c in self._children:
            if name and getattr(c, "tag", None) != name:
                continue
            if class_ and class_ not in (c.attrs.get("class") or ""):
                continue
            if "title" in kwargs and kwargs["title"] is True and not c.attrs.get("title"):
                continue
            return c
        return None

    def find_all(self, name=None, **kwargs):
        return [c for c in self._children if name is None or getattr(c, "tag", None) == name]


def _td(children, text=""):
    return FakeTag(text=text, children=children)


def test_fee_to_millions():
    assert _fee_to_millions("€87.50M") == 87.5
    assert _fee_to_millions("€40.00M") == 40.0
    assert _fee_to_millions("€1.20M") == 1.2
    assert _fee_to_millions("€500k") == 0.5
    assert _fee_to_millions("€1.00bn") == 1000.0
    assert _fee_to_millions("free transfer") is None
    assert _fee_to_millions("-") is None
    assert _fee_to_millions("?") is None
    assert _fee_to_millions("") is None
    assert _fee_to_millions("End of loan 30/06/2026") is None


def test_parse_fee_collapses_whitespace():
    assert _parse_fee("  €40.00M \n ") == "€40.00M"
    assert _parse_fee("") == ""


def test_player_name_prefers_title():
    link = FakeTag(text="Bruno Guimarães", attrs={"title": "Bruno Guimarães"}, tag="a")
    desktop = FakeTag(text="Bruno Guimarães", attrs={"class": "hide-for-small"}, tag="span")
    mobile = FakeTag(text="B. Guimarães", attrs={"class": "show-for-small"}, tag="span")
    td = _td([desktop, mobile], text="Bruno GuimarãesB. Guimarães")
    # title 优先
    assert _player_name(td) == "Bruno Guimarães"
    # 无 title 时取桌面版 span，而不是拼接结果
    link2 = FakeTag(text="Bruno Guimarães", attrs={}, tag="a")
    td2 = _td([FakeTag(text="Bruno Guimarães", attrs={"class": "hide-for-small"}, tag="span", children=[link2]),
               FakeTag(text="B. Guimarães", attrs={"class": "show-for-small"}, tag="span")],
              text="Bruno GuimarãesB. Guimarães")
    assert _player_name(td2) == "Bruno Guimarães"


def test_nationality_from_flag_images():
    img1 = FakeTag(attrs={"title": "Brazil", "alt": "Brazil"}, tag="img")
    img2 = FakeTag(attrs={"title": "Spain", "alt": "Spain"}, tag="img")
    assert _nationality(_td([img1, img2])) == "Brazil / Spain"
    assert _nationality(_td([img1])) == "Brazil"
    assert _nationality(_td([])) == ""


def test_no_mock_data_in_package():
    """回归防护：包内不得出现"模拟数据"生成逻辑。

    原仓库的 football_stats.py 抓取失败时返回 mock 数据并标注
    "数据来源：英超官网"，会把假数据当成真数据。重构后不允许再有。
    """
    pkg_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "premierleague"
    )
    # 注意：模块 docstring / 注释里会提到「模拟数据」这三个字（说明历史问题），
    # 所以用 AST 剥离 docstring 后只扫**可执行代码**。
    import ast

    banned = ["create_mock_data", "mock_data", "Haaland\": {", "Salah\": {"]
    for fname in os.listdir(pkg_dir):
        if not fname.endswith(".py"):
            continue
        path = os.path.join(pkg_dir, fname)
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=path)

        # 收集所有 docstring 节点，扫描时排除
        docstrings = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                doc = ast.get_docstring(node, clean=False)
                if doc is not None and node.body:
                    first = node.body[0]
                    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                        docstrings.add(id(first.value))

        code_parts = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if id(node) in docstrings:
                    continue
                code_parts.append(node.value)
            elif isinstance(node, ast.Name):
                code_parts.append(node.id)
            elif isinstance(node, ast.Attribute):
                code_parts.append(node.attr)
        code = "\n".join(code_parts)

        # 「模拟数据」只允许出现在否定声明里（如“不会用模拟数据替代官方数据”）
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            if id(node) in docstrings:
                continue  # docstring 是说明文字，不是可执行逻辑
            if "模拟数据" in node.value and "不会用" not in node.value:
                raise AssertionError(
                    f"{fname} 可执行代码中出现非否定语境的「模拟数据」: {node.value[:40]}"
                )
        for token in banned:
            assert token not in code, f"{fname} 仍含被禁用的模拟数据标记: {token}"


def test_unavailable_stats_declared():
    assert "assists" in UNAVAILABLE_STATS
    assert "goalInvAssist" in UNAVAILABLE_STATS


def test_report_marks_source():
    block = StatBlock(rank=1, name="X", team="Y", value=3, label="goals")
    text = report.render_table("进球榜", [block], "2025/26")
    assert "source: official" in text
    assert "2025/26" in text
    assert "X" in text


def test_report_unavailable_never_claims_official():
    text = report.render_unavailable("助攻榜", "官方接口 assists 实体当前返回 0 条")
    assert "source: unavailable" in text
    assert "source: official" not in text
    assert "不会用模拟数据替代" in text


def test_filter_transfers():
    t1 = Transfer("A", "25", "England", "ST", "ST", "€50M", "X", "Arsenal", "€40M", "In", "Arsenal")
    t2 = Transfer("B", "30", "France", "GK", "GK", "€10M", "Arsenal", "Y", "-", "Out", "Arsenal")
    t3 = Transfer("C", "22", "Brazil", "CB", "CB", "€5M", "Z", "W", "€3M", "In", "Chelsea")
    all_t = [t1, t2, t3]

    assert len(filter_transfers(all_t, club="Arsenal")) == 2
    assert len(filter_transfers(all_t, transfer_type="In")) == 2
    assert len(filter_transfers(all_t, min_fee_m=30)) == 1
    assert filter_transfers(all_t, min_fee_m=30)[0].player == "A"
    # 未知类型不过滤
    assert len(filter_transfers(all_t, transfer_type="Unknown")) == 3


def test_to_records_has_numeric_fee():
    t = Transfer("A", "25", "England", "ST", "ST", "€50M", "X", "Arsenal", "€40M", "In", "Arsenal")
    recs = to_records([t])
    assert recs[0]["转会费(百万欧)"] == 40.0
    assert recs[0]["球员"] == "A"


def test_fetch_error_kinds():
    err = FetchError("x", kind="empty")
    assert err.kind == "empty"
    assert "x" in str(err)


def _run_all():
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
