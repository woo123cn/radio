# -*- coding: utf-8 -*-
"""五段编排（10.3 / 10.5 / 11.2 / 11.4）：
先小样本验证（30 条分层抽样）再对 260 条全量实测；小样本阶段不写 latest、不覆盖正式产物。
"""
from __future__ import annotations

from . import collector, config as C, grader, mapper, prober, publisher, schema
from .models import ProbeReport
from .util import limited_map, utc_now_iso


def _probe_all(candidates, mode: str) -> dict:
    pairs = limited_map(candidates, lambda c: prober.probe_one(c, mode=mode),
                         limit=C.SAMPLE_DOMAIN_CLASSES + 1)
    return {c.id: (r or None) for c, r in pairs}


def _report(mode: str, state: dict, catalog, evidences: dict) -> ProbeReport:
    grades = [e.grade for e in evidences.values() if e]
    return ProbeReport(
        generatedAt=utc_now_iso(), mode=mode,
        sourceSha=str(state.get("sha") or ""),
        total=len(evidences), passed=grades.count("pass"),
        degraded=grades.count("degraded"), rejected=grades.count("reject"),
        fallbackUsed=bool(state.get("fallbackUsed")),
        details=[{"id": k, "grade": v.grade, "ttfbMs": v.ttfbMs,
                  "firstFrameMs": v.firstFrameMs, "rmsDb": v.rmsDb}
                 for k, v in evidences.items() if v],
    )


def _require_candidates(candidates, where: str) -> None:
    """11.3 断供兜底保护：源清单与本地快照都不可用（0 候选）时中止，绝不发布空目录。"""
    if not candidates:
        raise RuntimeError(
            f"{where} 终止：源清单不可用（0 条候选），不写 latest、不覆盖正式产物（11.3 断供兜底）")


def run_sample() -> dict:
    """10.5 小样本：30 条分层抽样 + 六项通过条件判定由 radio_cloud.sampling 承接。"""
    from .sampling import stratified_sample
    candidates, state = collector.collect(force=True)
    _require_candidates(candidates, "sample")
    sample = stratified_sample(candidates, C.SAMPLE_SIZE)
    evidences = {c.id: r for c, r in limited_map(
        sample, lambda c: prober.probe_one(c, mode="deep"), limit=C.SAMPLE_DOMAIN_CLASSES + 1)}
    kept, kept_ev = grader.keep(sample, evidences)
    catalog = mapper.build(kept, kept_ev)
    errors = schema.validate(catalog)
    return {"sample": len(sample), "kept": len(kept), "validation": errors,
            "state": state, "catalog": catalog,
            "note": "小样本阶段不写 latest、不覆盖正式产物（10.3）"}


def run_full() -> dict:
    """260 条全量实测：Collector → Prober(deep) → Grader → Mapper → Publisher。"""
    candidates, state = collector.collect()
    _require_candidates(candidates, "full")
    evidences = _probe_all(candidates, "deep")
    kept, kept_ev = grader.keep(candidates, evidences)
    if not kept:
        raise RuntimeError(
            "full 终止：全部频道复检均不可达（网络异常或探测环境受限），不发布空目录（11.3）")
    catalog = mapper.build(kept, kept_ev)
    report = _report("full", state, catalog, evidences)
    return {"state": state, "catalog": catalog,
            "publish": publisher.publish(catalog, report, mode="full",
                                        changed=bool(state.get("changed")))}


def run_daily() -> dict:
    """11.2 每日轻量复检：连通性 + 短时声音采样，增量更新 catalog 并刷新 latest。"""
    candidates, state = collector.collect()
    _require_candidates(candidates, "daily")
    evidences = _probe_all(candidates, "light")
    kept, kept_ev = grader.keep(candidates, evidences, mode="light")
    if not kept:
        raise RuntimeError(
            "daily 终止：全部频道复检均不可达（网络异常或探测环境受限），不刷新 latest（11.3）")
    catalog = mapper.build(kept, kept_ev)
    report = _report("daily", state, catalog, evidences)
    return {"state": state, "catalog": catalog,
            "publish": publisher.publish(catalog, report, mode="daily")}


def run_weekly() -> dict:
    """11.2 每周深度复检：完整 Prober / Grader 阈值 + 全量五段流水线重跑。"""
    return run_full()
