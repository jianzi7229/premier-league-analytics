# 英超数据分析（Premier League Analytics）

一个纯 Python 的英超数据工具包：**官方数据接口 + Transfermarkt 转会抓取 + 可追溯的数据来源标注**。

> 本仓库前身是 `today-eat`（曾为「今日吃什么」+「足球分析」的混合体），
> 现已更名为 `premier-league-analytics` 并专注于英超数据分析。
> 食物推荐部分已由独立项目 [lunch-picker](https://github.com/jianzi7229/lunch-picker) 取代。

---

## 特性

- **只用真实数据**：所有榜单来自英超官网官方数据接口（`footballapi.pulselive.com`），不含模拟数据。
- **来源可追溯**：每份报告都标注 `source: official` / `third-party` / `unavailable`。
- **拿不到就说拿不到**：官方接口未提供的统计项（如助攻榜）会显式报错，**不用假数据顶替**。
- **单一数据源**：URL、UA、超时、重试、缓存只在一处定义（`premierleague/config.py`）。
- **JSON 缓存**，不使用 pickle（反序列化即代码执行）。

## 安装

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

需要 Python 3.9+。

## 用法

```bash
# 可用赛季
python -m premierleague.cli seasons

# 进球榜（--season 支持 "2025/26" 或赛季 ID）
python -m premierleague.cli scorers --season 2025/26 --limit 20

# 出场榜
python -m premierleague.cli appearances --limit 10

# 助攻榜 —— 官方接口当前不提供，会显式说明并以非零码退出
python -m premierleague.cli assists

# 转会表：筛选 + 导出 CSV
python -m premierleague.cli transfers --club Arsenal --min-fee 30 --csv transfers.csv
python -m premierleague.cli transfers --type Out --limit 20

# 球员档案（官方数据 + 主观分析分开呈现）
python -m premierleague.cli player "Erling Haaland"

# 摘要报告
python -m premierleague.cli summary
```

### Python API

```python
from premierleague import api, transfers, profiles

for b in api.top_scorers("2025/26", limit=10):
    print(b.rank, b.name, b.team, b.value, b.source)

ts = transfers.fetch_transfers()
big = transfers.filter_transfers(ts, min_fee_m=30)

p = profiles.get_profile("Erling Haaland")
print(p.official["team"], p.official.get("goals"))
print(p.editorial.playing_style if p.editorial else "（无主观分析）")
```

## 数据来源与口径

| 数据 | 来源 | source |
|---|---|---|
| 进球榜 / 出场榜 / 球员基础信息 | 英超官网官方接口 `footballapi.pulselive.com` | `official` |
| 赛季列表 | 同上 `/competitions/1/compseasons` | `official` |
| 转会表 | Transfermarkt | `third-party` |
| 球员主观分析（潜力/风格/建议） | 人工撰写 | `editorial` |

### 已知限制

- **官方接口当前不提供** `assists`、`goalInvAssist`、`cleanSheet`、`minutesPlayed`。
  这些命令会明确报错并说明原因，不会返回编造的数据。
- Transfermarkt 页面结构变动时，转会抓取会抛 `FetchError` 而不是静默返回空列表。
- 抓取到的数据缓存在 `data/cache/`（24 小时），该目录已 gitignore。

### 合规提示

- 转会数据版权归 Transfermarkt 所有，本项目仅供个人学习分析，请勿商业使用或再分发。
- 建议抓取频率控制在合理范围，遵守目标站点的 `robots.txt` 与服务条款。
- 仓库不包含第三方站点的 HTML 快照。

## 测试

```bash
# 离线单元测试（不需要网络）
.venv/bin/python tests/test_offline.py

# 联网集成测试（需要外网，默认跳过）
PL_ONLINE_TESTS=1 .venv/bin/python tests/test_online.py
```

## 目录结构

```
premierleague/
  config.py      常量：URL / UA / 超时 / 赛季 ID
  client.py      网络层：重试、超时、JSON 缓存、FetchError
  api.py         官方数据接口访问层
  transfers.py   Transfermarkt 转会抓取与解析
  profiles.py    球员档案（官方数据 / 主观分析分离）
  report.py      报告渲染（强制标注 source）
  cli.py         命令行入口
tests/
  test_offline.py  离线单元测试
  test_online.py   联网集成测试
```

## License

MIT，见 [LICENSE](LICENSE)。
