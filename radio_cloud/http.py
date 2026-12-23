# -*- coding: utf-8 -*-
"""极简 HTTP 客户端：统一超时、请求头原样组装、异常降级为 None。

与客户端约定一致：地址 / 请求头 / 请求体由 config.py 集中登记，未配置不发起请求。
"""
from __future__ import annotations

import time
import urllib.error
import urllib.request

from . import config as C


DEFAULT_TIMEOUT_S = 8.0
AUDIO_CONTENT_TYPES = ("audio/", "application/octet-stream", "application/vnd.apple.mpegurl",
                       "application/x-mpegurl", "audio/mpegurl")


def request(url: str, *, headers: dict | None = None, body: str | None = None,
            timeout: float = DEFAULT_TIMEOUT_S, stream: bool = False):
    """返回 (response, ttfbMs)；异常返回 (None, 0)。stream=True 时保留响应体供解码计时。"""
    if not C.is_configured(url):
        return None, 0
    req = urllib.request.Request(url, data=body.encode("utf-8") if body else None,
                                 headers=dict(headers or {}), method="POST" if body else "GET")
    t0 = time.monotonic()
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        ttfb = int((time.monotonic() - t0) * 1000)
        return resp, ttfb
    except (urllib.error.URLError, OSError, TimeoutError):
        return None, 0


def fetch_text(url: str, *, headers: dict | None = None,
               timeout: float = DEFAULT_TIMEOUT_S) -> str | None:
    resp, _ = request(url, headers=headers, timeout=timeout)
    if resp is None:
        return None
    try:
        return resp.read().decode("utf-8", errors="replace")
    except OSError:
        return None


def content_type_ok(resp) -> bool:
    ct = (resp.headers.get("Content-Type", "") if resp else "").lower()
    return any(x in ct for x in AUDIO_CONTENT_TYPES) or "m3u8" in ct
