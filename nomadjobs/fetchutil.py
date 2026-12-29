"""礼貌的 HTTP 抓取工具：自报身份、限速、超时、有限重试、支持 gzip。"""

from __future__ import annotations

import gzip
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .config import DEFAULT_TIMEOUT, MAX_RETRIES, MIN_HOST_INTERVAL, USER_AGENT


class FetchError(RuntimeError):
    """抓取失败（网络错误或非 2xx 响应）。"""


_last_hit: dict[str, float] = {}


def _throttle(host: str) -> None:
    last = _last_hit.get(host)
    if last is not None:
        wait = MIN_HOST_INTERVAL - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
    _last_hit[host] = time.monotonic()


def polite_get(
    url: str,
    *,
    timeout: int = DEFAULT_TIMEOUT,
    retries: int = MAX_RETRIES,
    headers: dict[str, str] | None = None,
) -> bytes:
    """GET 一个 URL 并返回响应体字节。失败时抛出 FetchError。"""
    host = urlsplit(url).netloc.lower()
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, application/xml, text/xml, text/html;q=0.9, */*;q=0.5",
        "Accept-Encoding": "gzip, deflate",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    if headers:
        req_headers.update(headers)

    last_err: FetchError | None = None
    for attempt in range(retries + 1):
        _throttle(host)
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                enc = (resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in enc:
                    raw = gzip.decompress(raw)
                return raw
        except urllib.error.HTTPError as exc:
            last_err = FetchError(f"HTTP {exc.code} {exc.reason}")
            if exc.code < 500 and exc.code != 429:
                break  # 4xx 不重试（403/404 等重试也无效）
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            last_err = FetchError(f"网络错误：{reason}")
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    raise last_err or FetchError("未知抓取错误")
