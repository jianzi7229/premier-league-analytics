"""集中常量：所有 URL、UA、超时、赛季 ID 只在这里定义一处。"""

# 官方数据 API（英超官网前端使用的 Pulse Live 接口）
API_BASE = "https://footballapi.pulselive.com/football"

# 英超 competition id
PL_COMP_ID = 1

# 赛季 ID —— 通过 API 的 /compseasons 端点动态获取，详见 api.list_seasons()
# 这里只保留常用赛季作为兜底默认值。
SEASON_IDS = {
    "2026/27": 841,
    "2025/26": 777,
    "2024/25": 719,
    "2023/24": 578,
    "2022/23": 489,
}

DEFAULT_SEASON = "2025/26"

# Transfermarkt 转会页
TRANSFERMARKT_URL = (
    "https://www.transfermarkt.com/premier-league/transfers/wettbewerb/GB1"
)

# 统一 UA：所有请求共用一个来源，不再各脚本各写一份。
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# 默认请求头
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Origin": "https://www.premierleague.com",
    "Referer": "https://www.premierleague.com/",
}

# 超时（秒）。原脚本有 5 / 10 / 15 三种不统一的值，统一为 15。
REQUEST_TIMEOUT = 15

# 重试次数与退避
RETRY_TIMES = 3
RETRY_BACKOFF = 1.5

# 缓存目录（相对包根）
CACHE_DIR = "data/cache"

# 缓存有效期（秒）：24 小时
CACHE_TTL = 24 * 60 * 60
