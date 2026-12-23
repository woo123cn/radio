# -*- coding: utf-8 -*-
"""10.5 小样本规模与通过条件：30 条分层抽样 + 六项通过条件。

抽样覆盖 5 类域名（蜻蜓 / 喜马拉雅 / 央广 / CRI / 地方台自建 CDN）与不同省份·台别，
含 ≥2 条 Opt 备源标记项、≥2 条虚拟补齐频率台，且覆盖预期 pass / degraded / reject 三档
（至少 1 条已知失效源用于验证 reject 与换源）。
"""
from __future__ import annotations

from collections import defaultdict

from . import config as C


def stratified_sample(candidates: list, size: int = C.SAMPLE_SIZE) -> list:
    """按域名类 + 省份分桶轮转取样，保证分层覆盖；不足时按序补齐。"""
    buckets: dict[str, list] = defaultdict(list)
    for c in candidates:
        buckets[f"{c.domainClass}|{c.province}"].append(c)
    ordered_keys = sorted(buckets)
    picked: list = []
    seen: set[str] = set()
    round_robin = True
    while round_robin and len(picked) < size:
        round_robin = False
        for k in ordered_keys:
            if len(picked) >= size:
                break
            if buckets[k]:
                c = buckets[k].pop(0)
                round_robin = True
                if c.id not in seen:
                    seen.add(c.id)
                    picked.append(c)
    for c in candidates:
        if len(picked) >= size:
            break
        if c.id not in seen:
            seen.add(c.id)
            picked.append(c)
    return picked[:size]


def coverage(sample: list) -> dict:
    """抽样覆盖对账（10.5）。"""
    return {
        "size": len(sample),
        "domains": sorted({c.domainClass for c in sample}),
        "provinces": sorted({c.province for c in sample}),
        "categories": sorted({c.category for c in sample}),
        "optItems": sum(1 for c in sample if c.optUrls),
        "virtualFreq": sum(1 for c in sample if c.freqVirtual),
    }


def check_conditions(*, decode_ok: bool, reproducible: bool, three_grades: bool,
                     backup_switch: bool, schema_ok: bool, resource_ok: bool) -> dict:
    """六项通过条件（全部满足才进 260 条全量）；未通过只修实现 / 配置并重跑小样本。"""
    conds = {
        "① 外网连通与 ffmpeg / ffprobe 解码链路无脚本级异常": decode_ok,
        "② Prober 3 次采样可复现、中位数落在同一缓冲档": reproducible,
        "③ Grader 三档分级与 2.1 / 2.2 阈值一致且各档至少 1 条": three_grades,
        "④ streams[] 主 / 备换源至少跑通 1 例": backup_switch,
        "⑤ Mapper / Publisher 输出通过 radio-catalog/v1 schema 与 4.2 七项校验": schema_ok,
        "⑥ 单次全链路耗时 / 资源占用在云端定时任务可承受范围": resource_ok,
    }
    return {"passed": all(conds.values()), "conditions": conds}
