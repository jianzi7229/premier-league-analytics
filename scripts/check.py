"""预提交检查：一条命令跑完所有离线校验。

用法：
    python scripts/check.py
    .venv/bin/python scripts/check.py

检查项：
1. 语法可编译
2. 离线单元测试
3. 导入冒烟
4. CLI 可用
5. 仓库卫生（无 pyc、无大文件、无第三方 HTML 快照、无秘密）
"""

from __future__ import annotations

import ast
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "premierleague")
TESTS = os.path.join(ROOT, "tests")

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(api[_-]?key|secret|token|password)\s*[=:]\s*[\"'][^\"'\s]{12,}[\"']"),
]


class Result:
    def __init__(self):
        self.passed = 0
        self.failed = 0

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        if ok:
            self.passed += 1
            print(f"  ok   {name}")
        else:
            self.failed += 1
            print(f"  FAIL {name}: {detail}")


def py_files() -> list:
    out = []
    for base in (PKG, TESTS, os.path.join(ROOT, "scripts")):
        for dirpath, _dirnames, filenames in os.walk(base):
            if "__pycache__" in dirpath or ".venv" in dirpath:
                continue
            for fn in filenames:
                if fn.endswith(".py"):
                    out.append(os.path.join(dirpath, fn))
    return out


def main() -> int:
    r = Result()
    print("▶ 语法检查")
    for f in py_files():
        try:
            with open(f, encoding="utf-8") as fh:
                ast.parse(fh.read(), filename=f)
            r.check(os.path.relpath(f, ROOT), True)
        except SyntaxError as exc:
            r.check(os.path.relpath(f, ROOT), False, str(exc))

    print("▶ 离线单元测试")
    proc = subprocess.run(
        [sys.executable, "-W", "ignore", os.path.join(TESTS, "test_offline.py")],
        capture_output=True,
        text=True,
    )
    r.check("tests/test_offline.py", proc.returncode == 0, proc.stdout.strip().splitlines()[-1] if proc.stdout else proc.stderr[-200:])

    print("▶ 导入冒烟")
    proc = subprocess.run(
        [sys.executable, "-W", "ignore", "-c", "import premierleague; print(premierleague.__version__)"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    r.check("import premierleague", proc.returncode == 0, proc.stderr[-200:])

    print("▶ CLI 冒烟")
    proc = subprocess.run(
        [sys.executable, "-W", "ignore", "-m", "premierleague.cli", "--help"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    r.check("cli --help", proc.returncode == 0, proc.stderr[-200:])

    print("▶ 仓库卫生")
    tracked = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, cwd=ROOT
    ).stdout.split()
    pyc = [f for f in tracked if f.endswith(".pyc") or "__pycache__" in f]
    r.check("无提交的 pyc/__pycache__", not pyc, ", ".join(pyc))

    big = []
    for f in tracked:
        p = os.path.join(ROOT, f)
        if os.path.exists(p) and os.path.getsize(p) > 512 * 1024:
            big.append(f"{f} ({os.path.getsize(p)//1024}KB)")
    r.check("无超过 512KB 的提交文件", not big, ", ".join(big))

    html_snapshots = [f for f in tracked if f.endswith(".html")]
    r.check("无第三方站点 HTML 快照", not html_snapshots, ", ".join(html_snapshots))

    print("▶ 秘密扫描")
    hits = []
    for f in tracked:
        p = os.path.join(ROOT, f)
        if not os.path.exists(p) or os.path.getsize(p) > 2 * 1024 * 1024:
            continue
        try:
            with open(p, "r", encoding="utf-8", errors="ignore") as fh:
                content = fh.read()
        except OSError:
            continue
        for pat in SECRET_PATTERNS:
            if pat.search(content):
                hits.append(f"{f} ~ {pat.pattern[:30]}")
    r.check("无硬编码凭据", not hits, "; ".join(hits))

    print("▶ 危险调用扫描")
    danger = []
    for f in py_files():
        with open(f, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=f)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = node.func
                name = getattr(fn, "id", None) or getattr(fn, "attr", None)
                if name in ("eval", "exec", "os.system", "shell=True"):
                    danger.append(f"{os.path.relpath(f, ROOT)}: {name}")
    r.check("无 eval/exec/os.system", not danger, "; ".join(danger))

    print(f"\n{r.passed} 项通过，{r.failed} 项失败")
    return 1 if r.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
