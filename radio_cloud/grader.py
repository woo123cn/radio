# -*- coding: utf-8 -*-
"""Grader（2.1 / 2.2 / 2.3 / 10.2）：按 pass / degraded / reject 三档分级剔除。"""
from __future__ import annotations

from . import config as C
from .models import Candidate, ProbeEvidence, Stream
from .util import utc_now_iso


def grade(ev: ProbeEvidence) -> str:
    """缓冲 ≤3s pass / 3–6s degraded / >6s 或超时 reject；
    声音需 有声帧占比 ≥80%、平均 RMS > -45dBFS、峰值 > -20dBFS、全程 < -50dBFS 判无声。
    """
    if ev.firstFrameMs <= 0:
        return "reject"
    voiced_ratio = 1.0 - ev.silentRatio
    silent = (ev.rmsDb < C.FULL_SILENCE_DBFS or ev.peakDb < C.FULL_SILENCE_DBFS)
    sound_ok = (voiced_ratio >= C.VOICED_FRAME_RATIO_MIN
                and ev.rmsDb > C.RMS_DBFS_MIN
                and ev.peakDb > C.PEAK_DBFS_MIN
                and not silent)
    if not sound_ok:
        return "reject"               # 全程静音 / 硬失败
    if ev.firstFrameMs <= C.BUFFER_PASS_MS:
        return "pass"
    if ev.firstFrameMs <= C.BUFFER_DEGRADED_MS:
        return "degraded"
    return "reject"


def apply_history(ev: ProbeEvidence, channel_id: str,
                 history: dict[str, int] | None = None) -> ProbeEvidence:
    """2.3 连续失败自动剔除并触发备用源（CONSECUTIVE_FAIL_LIMIT）。

    history: 频道 id → 历史连续失败次数，由每日 / 每周复检持久化传入。
    """
    h = history or {}
    prev = int(h.get(channel_id, 0))
    if ev.grade == "reject":
        ev.consecutiveFailures = max(ev.consecutiveFailures, prev + 1)
    else:
        ev.consecutiveFailures = 0
    ev.checkedAt = utc_now_iso()
    return ev


def keep(candidates: list[Candidate], evidences: dict[str, ProbeEvidence],
         *, mode: str = "full",
         history: dict[str, int] | None = None) -> tuple[list[Candidate], dict[str, ProbeEvidence]]:
    """返回可进 Mapper 的集合（pass + degraded）；reject 剔除。
    degraded 降优先级、优先挂备用流在 Mapper 的 streams[] 落地。
    """
    kept: list[Candidate] = []
    kept_ev: dict[str, ProbeEvidence] = {}
    for c in candidates:
        ev = evidences.get(c.id)
        if ev is None:
            continue
        ev.grade = grade(ev)
        ev = apply_history(ev, c.id, history)
        if ev.consecutiveFailures >= C.CONSECUTIVE_FAIL_LIMIT:
            continue
        if ev.grade in ("pass", "degraded"):
            kept.append(c)
            kept_ev[c.id] = ev
    return kept, kept_ev


def _is_hls(url: str) -> bool:
    """按 URL 路径判断 HLS（忽略 ?aac 等查询串）；备源的 .ts / .mp3 直连不误标 hls。"""
    return (url or "").split("?", 1)[0].lower().endswith(".m3u8")


def streams_for(c: Candidate, ev: ProbeEvidence) -> list[Stream]:
    """3.2 / 10.2：主 / 备地址 + priority；degraded 优先挂备用流。"""
    out = [Stream(url=c.url, priority=0, hls=_is_hls(c.url))]
    for i, u in enumerate(c.optUrls, start=1):
        out.append(Stream(url=u, priority=i + (0 if ev.grade == "degraded" else 1),
                          hls=_is_hls(u)))
    return sorted(out, key=lambda s: s.priority)
