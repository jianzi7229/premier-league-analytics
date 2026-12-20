"""网络客户端：统一超时、重试、错误分类与磁盘缓存。

设计要点（对应重构前的历史缺陷）：
1. 旧脚本散落着 timeout=5/10/15 三种值，且有脚本完全没写 timeout
   —— 统一到 `config.REQUEST_TIMEOUT`。
2. 旧脚本用 `pickle` 存缓存（反序列化即代码执行）—— 改用 JSON 缓存。
3. 旧脚本抓取失败时静默返回模拟数据却标注官方来源 —— 这里把
   「抓取失败」变成一个显式异常 `FetchError`，由调用方决定是否降级，
   并且降级信息永远带 `source="mock"` 标记，不会冒充真实数据。
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from typing import Any, Optional

from . import config

log = logging.getLogger(__name__)


class FetchError(RuntimeError):
    """网络抓取失败。

    `kind` 区分失败原因，便于上层决定是否降级：
    - "network"   连接/超时
    - "http"      HTTP 状态码非 2xx
    - "parse"     响应解析失败
    - "empty"     响应成功但无数据
    """

    def __init__(self, message: str, kind: str = "network", url: str = ""):
        super().__init__(message)
        self.kind = kind
        self.url = url


def _cache_path(url: str, suffix: str = ".json") -> str:
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), config.CACHE_DIR)
    os.makedirs(root, exist_ok=True)
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return os.path.join(root, f"{digest}{suffix}")


def _read_cache(path: str, ttl: int) -> Optional[str]:
    if not os.path.exists(path):
        return None
    if ttl and (time.time() - os.path.getmtime(path)) > ttl:
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def _write_cache(path: str, payload: str) -> None:
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(payload)
    except OSError as exc:  # 缓存写失败不应影响主流程
        log.warning("写缓存失败 %s: %s", path, exc)


def _request(url: str, headers: Optional[dict] = None) -> "requests.Response":  # noqa: F821
    import requests  # 延迟导入，便于无依赖环境使用本模块的纯函数部分

    last_exc: Optional[Exception] = None
    for attempt in range(1, config.RETRY_TIMES + 1):
        try:
            resp = requests.get(
                url,
                headers={**config.HEADERS, **(headers or {})},
                timeout=config.REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            return resp
        except Exception as exc:  # requests.RequestException 及解析前的异常
            last_exc = exc
            if attempt < config.RETRY_TIMES:
                backoff = config.RETRY_BACKOFF ** attempt
                log.warning("请求失败(%s/%s) %s: %s，%.1fs 后重试", attempt, config.RETRY_TIMES, url, exc, backoff)
                time.sleep(backoff)
    raise FetchError(f"请求失败: {last_exc}", kind="network", url=url)


def fetch_json(url: str, *, use_cache: bool = True, ttl: Optional[int] = None) -> Any:
    """抓取并解析 JSON，失败抛 `FetchError`。"""
    ttl = config.CACHE_TTL if ttl is None else ttl
    cache_file = _cache_path(url)
    if use_cache:
        cached = _read_cache(cache_file, ttl)
        if cached is not None:
            try:
                return json.loads(cached)
            except json.JSONDecodeError:
                log.warning("缓存损坏，忽略: %s", cache_file)

    resp = _request(url)
    text = resp.text
    if not text.strip():
        raise FetchError("响应为空", kind="empty", url=url)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise FetchError(f"JSON 解析失败: {exc}", kind="parse", url=url) from exc
    if use_cache:
        _write_cache(cache_file, text)
    return data


def fetch_html(url: str, *, use_cache: bool = True, ttl: Optional[int] = None) -> str:
    """抓取 HTML 文本，失败抛 `FetchError`。"""
    ttl = config.CACHE_TTL if ttl is None else ttl
    cache_file = _cache_path(url, suffix=".html")
    if use_cache:
        cached = _read_cache(cache_file, ttl)
        if cached is not None:
            return cached

    resp = _request(url)
    text = resp.text
    if not text.strip():
        raise FetchError("响应为空", kind="empty", url=url)
    if use_cache:
        _write_cache(cache_file, text)
    return text
