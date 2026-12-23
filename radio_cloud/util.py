# -*- coding: utf-8 -*-
"""通用工具：归一化 URL、稳定 ID、短标签、FM 名称扩展解析、限速/重试/中位数。"""
from __future__ import annotations

import hashlib
import re
import statistics
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

from . import config as C

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_EXTINF = re.compile(r"^#EXTINF\s*:\s*-?\d+\s*(?:\([^)]*\))?\s*,?\s*(.*)$", re.I)
_OPT_SUFFIX = re.compile(r"\(Opt-\d+\)\s*$", re.I)
_AM_SW = re.compile(r"(?<![A-Za-z])(?:AM|SW|短波|中波)(?![A-Za-z])", re.I)
_FM_EXPLICIT = re.compile(r"(?:FM|MYFM)\s*(\d{2,3}(?:\.\d{1,2})?)", re.I)
_FM_LEADING_ZERO = re.compile(r"(?:FM|MYFM)\s*(0\d(?:\.\d{1,2})?)", re.I)
_FM_DECIMAL = re.compile(r"(?<!\d)(\d{2,3}\.\d{1,2})(?!\d)")
_FM_NUM = re.compile(r"(?<!\d)(\d{3,4})(?!\d)")
_DOMAIN_CLASSES = (
    ("ls.qingting.fm", "qingting"),
    ("live.xmcdn.com", "xmcdn"),
    ("cnr.cn", "cnr"),
    ("sk.cri.cn", "cri"),
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_url(url: str) -> str:
    """1.2 归一化 URL 去重：去空白、统一 scheme/host 小写、去默认端口、去末尾斜杠。"""
    u = (url or "").strip()
    if not u:
        return ""
    p = urlsplit(u)
    scheme = (p.scheme or "http").lower()
    host = (p.hostname or "").lower()
    port = p.port
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        port = None
    netloc = host + (f":{port}" if port else "")
    path = re.sub(r"/+$", "", p.path or "")
    return urlunsplit((scheme, netloc, path, p.query, ""))


def slug_from_url(url: str) -> str:
    """3.2 稳定 ID：URL 路径 slug（如 qingting-339）；无法取 slug 时用归一化 URL 哈希。"""
    p = urlsplit(normalize_url(url))
    seg = [s for s in (p.path or "").split("/") if s]
    tail = seg[-1] if seg else ""
    stem = re.sub(r"\.[a-zA-Z0-9]{1,5}$", "", tail)
    stem = re.sub(r"[^a-zA-Z0-9]+", "-", stem).strip("-").lower()
    if stem and len(stem) <= 48:
        return stem
    return "h-" + hashlib.sha1(normalize_url(url).encode("utf-8")).hexdigest()[:10]


def unique_id(url: str, used: set[str]) -> str:
    base = slug_from_url(url)
    candidate = base
    n = 1
    while candidate in used:
        n += 1
        candidate = f"{base}-{n}"
    used.add(candidate)
    return candidate


def short_label(name: str) -> str:
    """3.1：≤6–8 字、不换行、无 emoji / 控制字符，防凹槽溢出。"""
    s = unicodedata.normalize("NFKC", name or "")
    s = _CONTROL_CHARS.sub("", s)
    s = re.sub(r"\s+", "", s)
    # 去除 emoji / 符号类字符
    s = "".join(ch for ch in s if unicodedata.category(ch)[0] not in ("S", "C"))
    return s[:C.SHORT_LABEL_MAX] or "电台"


def domain_class(url: str) -> str:
    """10.5 分层抽样用的 5 类域名（第 5 类为地方台自建 CDN）。"""
    host = (urlsplit(url).hostname or "").lower()
    for needle, label in _DOMAIN_CLASSES:
        if needle in host:
            return label
    return "local"


def is_am_sw(name: str) -> bool:
    """3.2 / 10.1：17 条 AM / SW（16 AM + 1 SW 云南民族广播 SW7210）源头全数剔除。"""
    return bool(_AM_SW.search(name or ""))


def parse_fm_from_name(name: str) -> float | None:
    """3.2 名称扩展解析：支持 FM91.5 / FM97 / MYFM 88.0 / 101.8 / 1075 / 971。
    FM05 / FM07.5 按用户定案补百位 1；先剥 AM / SW 段、括号补充与 (Opt-N) 后缀，
    再按显式 FM、小数频率、旧式 3–4 位整数顺序解析；校验落 87–108。
    """
    s = _OPT_SUFFIX.sub("", name or "")
    s = _AM_SW.sub("", s)
    s = re.sub(r"\([^)]*\)", "", s)
    # 源清单 FM05 / FM07.5 疑漏百位 1，按用户定案补成 105 / 107.5；
    # 只处理显式 FM 后紧跟前导 0 的两位形式，不改其他数字或原始清单。
    m = _FM_LEADING_ZERO.search(s)
    if m:
        value = float(m.group(1)) + 100.0
        if C.FM_PARSE_MIN_MHZ <= value <= C.FM_PARSE_MAX_MHZ:
            return round(value, 1)
    patterns = ((_FM_EXPLICIT, False), (_FM_DECIMAL, False), (_FM_NUM, True))
    for pattern, divide in patterns:
        for m in pattern.finditer(s):
            raw = m.group(1)
            value = float(raw) / 10.0 if divide else float(raw)
            if C.FM_PARSE_MIN_MHZ <= value <= C.FM_PARSE_MAX_MHZ:
                return round(value, 1)
    return None


def parse_extinf(line: str) -> str:
    m = _EXTINF.match(line.strip())
    return (m.group(1) if m else "").strip()


def median(values: list[float]) -> float:
    """2.1 Prober：3 次不同时段取中位数。"""
    return statistics.median(values) if values else 0.0


def limited_map(items: list, fn, *, limit: int = 6, retries: int = 1,
                timeout_s: float = 8.0):
    """1.2 / 10.3 并发限速、超时重试贯穿全程；返回 [(item, result)]，异常由 fn 自行降级。"""
    results: list[tuple] = []
    with ThreadPoolExecutor(max_workers=max(1, limit)) as pool:
        future_map = {pool.submit(fn, it): it for it in items}
        for fut in as_completed(future_map):
            it = future_map[fut]
            try:
                results.append((it, fut.result(timeout=timeout_s)))
            except Exception:
                results.append((it, None))
    return results


def retry(fn, times: int = 1, delay_s: float = 0.5):
    last = None
    for i in range(times + 1):
        try:
            return fn()
        except Exception as e:      # noqa: BLE001 —— 网络类硬失败统一降级
            last = e
            if i < times:
                time.sleep(delay_s)
    return None if last else None
