# 数据样例

本目录存放**抓取结果的样例快照**，用于文档、测试和离线演示。

| 文件 | 内容 | 来源 | source |
|---|---|---|---|
| `top_scorers_2025-26.json` | 2025/26 赛季进球榜 Top 20 | 英超官网官方接口 | `official` |
| `transfers_over_20m.csv` | 转会费 ≥ 2000 万欧的转会记录 | Transfermarkt | `third-party` |

## 说明

- 快照仅用于展示数据结构，**不是数据源**。实时数据请用 `python -m premierleague.cli scorers`。
- 抓取缓存目录 `data/cache/` 已 gitignore（含第三方站点 HTML，不入库）。
- Transfermarkt 数据的版权归 Transfermarkt 所有，此处快照仅供个人学习分析使用。
