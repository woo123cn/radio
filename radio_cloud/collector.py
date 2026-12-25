# -*- coding: utf-8 -*-
"""Collector（1.2 / 3.2 / 10.2 / 11.2 / 11.3）：
pushed_at / commit SHA 门控 → 拉原始快照留档 → 归一化 URL 去重 → 剔 17 条 AM / SW
→ 按台名解析省份 / 城市与台别、解析 FM、提取 Opt 备源线索 → 候选池 260 条。
抓取阶段只做格式归一，不做有效性判断。
"""
from __future__ import annotations

import hashlib
import json
import re

from . import config as C
from .http import fetch_text
from .models import Candidate
from .util import (domain_class, is_am_sw, normalize_url, parse_extinf,
                   parse_fm_from_name, short_label, unique_id, utc_now_iso)


_PROVINCES = (
    "北京", "上海", "天津", "重庆", "河北", "山西", "辽宁", "吉林", "黑龙江",
    "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南",
    "广东", "海南", "四川", "贵州", "云南", "陕西", "甘肃", "青海", "台湾",
    "内蒙古", "广西", "西藏", "宁夏", "新疆", "香港", "澳门",
)
_CATEGORIES = (
    "新闻", "交通", "音乐", "经济", "文艺", "故事", "生活", "都市", "乡村",
    "交通广播", "音乐广播", "新闻广播", "经济广播", "文艺广播", "综合", "体育",
    "旅游", "教育", "戏曲", "评书", "健康", "汽车", "财经", "民族",
)
_EXPLICIT_FM = re.compile(r"FM\s*(\d{2,3}(?:\.\d)?)\s*MHz?", re.I)

def source_sha() -> str | None:
    """11.2：Gitee API pushed_at / commit SHA 变更检测门控（事件触发、非每日抓 m3u）。

    公开仓库可匿名；token 由 config.GITEE_TOKEN_ENV 指定，未配置走匿名。
    网络不可达时返回 None，由 collect() 降级沿用快照（11.3 断供兜底）。
    """
    base = C.gitee_api_base()
    url = f"{base}/repos/{C.GITEE_REPO}/commits?path={C.M3U_PATH}&per_page=1"
    headers = {}
    token = C.gitee_token()
    if token:
        headers["Authorization"] = f"token {token}"
    text = fetch_text(url, headers=headers, timeout=15)
    if not text:
        return None
    try:
        data = json.loads(text)
        sha = data[0].get("sha", "") if isinstance(data, list) and data else ""
        return sha or None
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def load_snapshot() -> tuple[str | None, str]:
    """11.3 断供兜底：主源不可用时降级启用原始快照 / 参考清单继续产出。"""
    C.PATHS.ensure()
    files = sorted(C.PATHS.snapshots.glob("*.m3u"), reverse=True)
    for f in files:
        return f.read_text(encoding="utf-8", errors="replace"), f.name
    return None, ""


def save_snapshot(text: str, sha: str) -> str:
    C.PATHS.ensure()
    name = f"{sha[:12] or 'snapshot'}-{utc_now_iso().replace(':', '')}.m3u"
    p = C.PATHS.snapshots / name
    p.write_text(text, encoding="utf-8")
    return p.name


def fetch_m3u() -> str | None:
    """拉 Gitee 主清单原始快照留档；只抓 1 个主清单，不做 OAuth / 签名 / 流地址合成。

    公开 raw 地址可直接读取；若收尾时改走 Gitee contents API，需按实际返回格式
    解析 base64 内容（该格式属待提供参数范围，本骨架不预设解析规则）。
    """
    url = f"https://gitee.com/{C.GITEE_REPO}/raw/master/{C.M3U_PATH}"
    headers = {}
    token = C.gitee_token()
    if token:
        headers["Authorization"] = f"token {token}"
    return fetch_text(url, headers=headers, timeout=25)


def _province_of(name: str) -> str:
    for p in _PROVINCES:
        if p in name:
            return p
    return "其他"


def _category_of(name: str) -> str:
    for c in _CATEGORIES:
        if c in name:
            return c
    return "综合"


def _explicit_fm(name: str) -> float | None:
    m = _EXPLICIT_FM.search(name or "")
    if not m:
        return None
    v = float(m.group(1))
    if C.FM_PARSE_MIN_MHZ <= v <= C.FM_PARSE_MAX_MHZ:
        return round(v, 1)
    return None


def parse_m3u(text: str) -> list[Candidate]:
    """1.2 / 3.2：解析 #EXTINF → 归一化 URL 去重 → 剔 AM / SW → 解析 FM / Opt / 三级维度。"""
    lines = (text or "").splitlines()
    used_urls: set[str] = set()
    used_ids: set[str] = set()
    out: list[Candidate] = []
    raw_count = 0
    pending_name = ""
    for line in lines:
        s = line.strip()
        if not s:
            continue
        if s.startswith("#EXTINF"):
            raw_count += 1
            pending_name = parse_extinf(s)
            continue
        if s.startswith("#") or not pending_name:
            continue
        url = normalize_url(s)
        if not url or url in used_urls:
            continue
        used_urls.add(url)
        name = pending_name.strip()
        pending_name = ""
        if is_am_sw(name):          # 17 条 AM / SW 源头全数剔除
            continue
        fm = _explicit_fm(name) or parse_fm_from_name(name)
        out.append(Candidate(
            id=unique_id(url, used_ids),
            name=name,
            url=url,
            province=_province_of(name),
            category=_category_of(name),
            freqMHz=fm,
            freqVirtual=fm is None,
            optUrls=[],
            domainClass=domain_class(url),
        ))
    # Opt 备源线索：同名 / 同 slug 的重复条目归为主地址的备源（3.2 / 10.1）
    by_name: dict[str, list[Candidate]] = {}
    for c in out:
        by_name.setdefault(c.name, []).append(c)
    for group in by_name.values():
        if len(group) > 1:
            head = group[0]
            head.optUrls = [g.url for g in group[1:]]
    # 记录口径，便于 10.5 / 11.1 对账；不强制 assert（快照与实时清单可能有偏差）
    _stats = {"raw_extinf": raw_count, "after_filter": len(out)}
    C.PATHS.ensure()
    (C.PATHS.candidates / "collector_stats.json").write_text(
        json.dumps(_stats, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def load_supplement() -> list[Candidate]:
    """补充源清单（config.SUPPLEMENT_PATH）：人工维护的补充条目，与主清单同口径进入候选池。

    只做格式归一（URL 归一化 / 剔 AM-SW / FM 解析 / 域名分类），不做有效性判断；
    文件缺失或格式错误时返回空列表，不影响主清单与断供兜底。
    """
    path = C.SUPPLEMENT_PATH
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    entries = data.get("entries") if isinstance(data, dict) else data
    if not isinstance(entries, list):
        return []
    out: list[Candidate] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        url = normalize_url(str(item.get("url") or ""))
        if not name or not url or is_am_sw(name):
            continue
        province = str(item.get("province") or "").strip() or _province_of(name)
        category = str(item.get("category") or "").strip() or _category_of(name)
        fm = item.get("freqMHz")
        try:
            fm = round(float(fm), 1) if fm is not None else None
        except (TypeError, ValueError):
            fm = None
        if fm is None or not (C.FM_PARSE_MIN_MHZ <= fm <= C.FM_PARSE_MAX_MHZ):
            fm = _explicit_fm(name) or parse_fm_from_name(name)
        opt_urls: list[str] = []
        for raw in item.get("optUrls") or []:
            u = normalize_url(str(raw))
            if u and u != url and u not in opt_urls:
                opt_urls.append(u)
        label = str(item.get("shortLabel") or "").strip() or None
        out.append(Candidate(
            id="",
            name=name,
            url=url,
            province=province,
            category=category,
            freqMHz=fm,
            freqVirtual=fm is None,
            optUrls=opt_urls,
            domainClass=domain_class(url),
            shortLabel=label,
        ))
    return out


def load_overrides() -> dict[str, dict]:
    """补充清单 overrides（2026-12-25 新增）：按归一化 URL 匹配主清单 / 补充条目，
    只覆盖展示与备源字段（name / shortLabel / optUrls），不改 URL、不改 ID、不改检测口径。
    用途：上游清单里带 "(Opt-2)" 后缀的台名、截断难看的短标签，以及给已有频道追加备源。
    """
    path = C.SUPPLEMENT_PATH
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    items = data.get("overrides") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return {}
    out: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        url = normalize_url(str(item.get("url") or ""))
        if not url:
            continue
        patch: dict = {}
        name = str(item.get("name") or "").strip()
        if name:
            patch["name"] = name
        label = str(item.get("shortLabel") or "").strip()
        if label:
            patch["shortLabel"] = label
        extra: list[str] = []
        for raw in item.get("optUrls") or []:
            u = normalize_url(str(raw))
            if u and u != url and u not in extra:
                extra.append(u)
        if extra:
            patch["optUrls"] = extra
        if patch:
            out[url] = patch
    return out


def apply_overrides(candidates: list[Candidate]) -> int:
    """把 overrides 的展示字段覆盖到 URL 匹配的候选；返回命中条数。"""
    overrides = load_overrides()
    if not overrides:
        return 0
    hit = 0
    for c in candidates:
        patch = overrides.get(normalize_url(c.url))
        if not patch:
            continue
        if "name" in patch:
            c.name = patch["name"]
        if "shortLabel" in patch:
            c.shortLabel = patch["shortLabel"]
        if "optUrls" in patch:
            merged = list(c.optUrls)
            for u in patch["optUrls"]:
                if u not in merged and u != c.url:
                    merged.append(u)
            c.optUrls = merged
        hit += 1
    return hit


def merge_supplement(candidates: list[Candidate]) -> tuple[list[Candidate], int]:
    """主清单候选 + 补充源合并：按归一化 URL 去重，补充条目 ID 沿用 unique_id 保证唯一；
    合并后再按 overrides 覆盖展示字段（主清单与补充条目都适用）。"""
    used_urls = {c.url for c in candidates}
    used_ids = {c.id for c in candidates}
    added = 0
    for c in load_supplement():
        if c.url in used_urls:
            continue
        c.id = unique_id(c.url, used_ids)
        used_urls.add(c.url)
        candidates.append(c)
        added += 1
    apply_overrides(candidates)
    return candidates, added


def collect(*, force: bool = False) -> tuple[list[Candidate], dict]:
    """门控主入口：仅 SHA 变化才重跑 Collector → Mapper；无变化跳过并沿用快照。"""
    sha = source_sha()
    state_file = C.PATHS.candidates / "source_state.json"
    C.PATHS.ensure()
    prev = {}
    if state_file.exists():
        try:
            prev = json.loads(state_file.read_text(encoding="utf-8"))
        except ValueError:
            prev = {}
    # 无 SHA 变更时沿用本地快照解析候选（changed=False、fallbackUsed=False）；
    # 仅当「需要抓取却抓取失败」才进入 11.3 断供兜底并标记 fallbackUsed。
    sha_changed = sha is not None and sha != prev.get("sha")
    need_fetch = force or sha_changed or not prev.get("sha")
    fallback_used = False
    text = None
    if need_fetch:
        text = fetch_m3u()
        if text:
            save_snapshot(text, sha or "unknown")
    if not text:
        text, snap = load_snapshot()
        fallback_used = need_fetch and bool(text)
        if fallback_used:
            sha = sha or prev.get("sha") or snap
    changed = bool(need_fetch and not fallback_used and text)
    candidates = parse_m3u(text) if text else []
    candidates, supplement_added = merge_supplement(candidates)
    state = {"sha": sha, "checkedAt": utc_now_iso(), "fallbackUsed": fallback_used,
             "changed": changed, "supplementAdded": supplement_added}
    state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    # 回写对账口径（主清单过滤后 + 补充源合并后），便于 gate / 11.1 对账
    stats_file = C.PATHS.candidates / "collector_stats.json"
    try:
        stats = json.loads(stats_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stats = {}
    stats.update({"merged_total": len(candidates), "supplement_added": supplement_added})
    stats_file.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    return candidates, state
