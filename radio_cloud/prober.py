# -*- coding: utf-8 -*-
"""Prober（2.1 / 2.2 / 2.3 / 11.4）：
两项硬指标「缓冲时间 + 是否有声音」，逐源留 probe 证据。
deep = 3 次不同时段取中位数 + 20–30s s16le PCM + 200ms 帧 RMS / 峰值全套阈值；
light = 每日轻量口径：连通性 + 短时声音采样，不跑完整阈值。
"""
from __future__ import annotations

import array
import math
import subprocess
import time

from . import config as C
from .http import content_type_ok, request
from .models import Candidate, ProbeEvidence
from .util import median, utc_now_iso

_SAMPLE_RATE = 16000
_BYTES_PER_SAMPLE = 2            # s16le
_FRAME_BYTES = int(_SAMPLE_RATE * C.PCM_FRAME_MS / 1000) * _BYTES_PER_SAMPLE


def _dbfs(rms: float) -> float:
    return 20 * math.log10(max(rms, 1e-9) / 32768.0)


def _pcm_metrics(pcm: bytes) -> tuple[float, float, float]:
    """按 200ms 帧算 RMS(dBFS) / 峰值 / 静音帧占比。"""
    if len(pcm) < _FRAME_BYTES:
        return C.FULL_SILENCE_DBFS - 10, C.FULL_SILENCE_DBFS - 10, 1.0
    a = array.array("h")
    a.frombytes(pcm[: len(pcm) // _BYTES_PER_SAMPLE * _BYTES_PER_SAMPLE])
    n = len(a)
    frames = n * _BYTES_PER_SAMPLE // _FRAME_BYTES
    rms_values: list[float] = []
    peak = 0
    voiced = 0
    for i in range(frames):
        chunk = a[i * (_FRAME_BYTES // 2): (i + 1) * (_FRAME_BYTES // 2)]
        if not chunk:
            continue
        sq = sum(v * v for v in chunk) / len(chunk)
        rms = math.sqrt(sq)
        rms_values.append(rms)
        peak = max(peak, max(abs(v) for v in chunk))
        if _dbfs(rms) > C.FULL_SILENCE_DBFS:
            voiced += 1
    frames = max(frames, 1)
    avg_rms = sum(rms_values) / max(len(rms_values), 1)
    return (_dbfs(avg_rms), _dbfs(peak), 1.0 - voiced / frames)


def _decode_pcm(url: str, seconds: int) -> tuple[bytes, int]:
    """流式读 + ffmpeg 解码：抓 N 秒 s16le PCM，并单独计时「首个可解码音频帧」。

    2.1 要求缓冲时间拆 TTFB 与首帧缓冲两段；若用整段抓流耗时当首帧缓冲，
    20–30s PCM 必然 >6s 而全数 reject，故以 stdout 首个 200ms 帧到达时间为准。
    失败返回 (b"", 0)。
    """
    ffmpeg = C.ffmpeg_bin()
    if not ffmpeg:
        return b"", 0
    cmd = [ffmpeg, "-nostdin", "-loglevel", "error", "-rw_timeout", "8000000",
           "-i", url, "-t", str(seconds), "-ac", "1", "-ar", str(_SAMPLE_RATE),
           "-f", "s16le", "pipe:1"]
    t0 = time.monotonic()
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        first = p.stdout.read(_FRAME_BYTES)
        first_frame_ms = int((time.monotonic() - t0) * 1000) if first else 0
        rest = p.stdout.read()
        p.stdout.close()
        p.wait(timeout=seconds + 10)
        if p.returncode != 0 or not first:
            return b"", first_frame_ms
        return first + rest, first_frame_ms
    except (subprocess.TimeoutExpired, OSError):
        return b"", int((time.monotonic() - t0) * 1000)


def _probe_once(c: Candidate, *, light: bool) -> ProbeEvidence:
    ev = ProbeEvidence(checks=1, checkedAt=utc_now_iso())
    resp, ttfb = request(c.url, timeout=8.0)
    if resp is None:
        ev.grade = "reject"
        ev.consecutiveFailures = 1
        return ev                     # DNS / 连接超时
    try:
        status = getattr(resp, "status", 200)
    finally:
        resp.close()
    if not (200 <= status < 300) or not content_type_ok(resp):
        ev.grade = "reject"           # HTTP 非 2xx / Content-Type 非音频
        ev.consecutiveFailures = 1
        return ev
    seconds = C.DAILY_LIGHT_PCM_SECONDS if light else C.PCM_SECONDS_MAX
    pcm, first_frame_ms = _decode_pcm(c.url, seconds)
    if not pcm:
        ev.grade = "reject"           # 无法解码 / 缓冲超时
        ev.consecutiveFailures = 1
        return ev
    rms_db, peak_db, silent_ratio = _pcm_metrics(pcm)
    ev.ttfbMs = ttfb
    ev.firstFrameMs = first_frame_ms
    ev.rmsDb = round(rms_db, 1)
    ev.peakDb = round(peak_db, 1)
    ev.silentRatio = round(silent_ratio, 3)
    return ev


def probe_one(c: Candidate, *, mode: str = "deep") -> ProbeEvidence:
    """mode: deep（完整 3 次采样中位数） / light（每日轻量单次短窗口）。"""
    light = mode == "light"
    if light:
        return _probe_once(c, light=True)
    samples = [_probe_once(c, light=False) for _ in range(C.PROBE_SAMPLES)]
    ok = [s for s in samples if s.firstFrameMs > 0]
    if not ok:
        ev = samples[0]
        ev.checks = C.PROBE_SAMPLES
        ev.consecutiveFailures = C.PROBE_SAMPLES
        return ev
    ev = ProbeEvidence(
        ttfbMs=int(median([s.ttfbMs for s in ok])),
        firstFrameMs=int(median([s.firstFrameMs for s in ok])),
        rmsDb=round(median([s.rmsDb for s in ok]), 1),
        peakDb=round(median([s.peakDb for s in ok]), 1),
        silentRatio=round(median([s.silentRatio for s in ok]), 3),
        checks=C.PROBE_SAMPLES,
        checkedAt=utc_now_iso(),
    )
    return ev
