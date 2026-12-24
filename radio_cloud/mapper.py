# -*- coding: utf-8 -*-
"""Mapper（3.1 / 3.2 / 3.3 / 10.4）：
按省份 / 地区 → 台别类别 → 频道建 tree 深度 3；稳定 ID 用 URL 路径 slug；
写 path / order / freqMHz / streams[] / probe；channelOrder 供 step(±1)。
"""
from __future__ import annotations

from . import config as C
from .grader import streams_for
from .models import Catalog, Channel, ProbeEvidence, TreeNode
from .util import short_label, utc_now_iso


def _assign_freq(channels: list[Channel]) -> None:
    """3.2 / 9：真实 FM 优先 + 名称扩展解析；剩余按 channelOrder 在 88–108 均分虚拟补齐；
    freqMHz ∈ 88–108 且唯一（4.2 校验）。不生成 MHz 跳台索引、不承载选台。
    """
    used: set[float] = set()
    step = (C.DIAL_MAX_MHZ - C.DIAL_MIN_MHZ) / max(len(channels) - 1, 1)
    for i, ch in enumerate(channels):
        # 真实 FM 优先；None / 越界（虚拟补齐台）按 channelOrder 在 88–108 均分
        base = ch.freqMHz
        if base is None or not (C.DIAL_MIN_MHZ <= base <= C.DIAL_MAX_MHZ):
            base = C.DIAL_MIN_MHZ + step * i
        v = round(min(max(base, C.DIAL_MIN_MHZ), C.DIAL_MAX_MHZ), 2)
        while v in used:
            v = round(v + 0.01, 2)
            if v > C.DIAL_MAX_MHZ:
                v = C.DIAL_MIN_MHZ
        used.add(v)
        ch.freqMHz = v


def build_tree(channels: list[Channel], labels: dict[str, str] | None = None) -> list[TreeNode]:
    """向下刷新、向上不回溯：父节点 children 整组替换，不建反向指针。"""
    labels = labels or {}
    provinces: dict[str, dict[str, list[str]]] = {}
    for ch in channels:
        p, cat = ch.path[0], ch.path[1]
        provinces.setdefault(p, {}).setdefault(cat, []).append(ch.id)
    roots: list[TreeNode] = []
    for pid, cats in provinces.items():
        children = []
        for cid, ids in cats.items():
            cat_label = labels.get(cid, cid.split("-c-")[-1])
            children.append(TreeNode(id=cid, label=cat_label,
                                     shortLabel=short_label(cat_label), channels=ids))
        p_label = labels.get(pid, pid.removeprefix("p-"))
        roots.append(TreeNode(id=pid, label=p_label, shortLabel=short_label(p_label),
                              children=children))
    return roots


def build(candidates: list[Candidate], evidences: dict[str, ProbeEvidence]) -> Catalog:
    """生成 catalog JSON 主体（Publisher 之前）。"""
    ordered = sorted(candidates, key=lambda c: (c.province, c.category, c.id))
    channels: list[Channel] = []
    labels: dict[str, str] = {}
    for i, c in enumerate(ordered):
        ev = evidences.get(c.id) or ProbeEvidence()
        pid = f"p-{c.province}"
        cid = f"{pid}-c-{c.category}"
        labels[pid] = c.province
        labels[cid] = c.category
        channels.append(Channel(
            id=c.id, name=c.name, shortLabel=short_label(c.shortLabel or c.name),
            program=None, favicon=None,          # 3.2 缺失用空占位，不阻塞播放
            freqMHz=c.freqMHz if c.freqMHz is not None else 0.0,
            path=[pid, cid, c.id], order=i,
            streams=streams_for(c, ev), probe=ev,
        ))
    _assign_freq(channels)
    # 3.2 / 9：freqMHz 唯一有序；channelOrder 按刻度升序，供 step(±1) 与指针滑动
    channels = sorted(channels, key=lambda ch: ch.freqMHz)
    for i, ch in enumerate(channels):
        ch.order = i
    cat = Catalog(
        generatedAt=utc_now_iso(),
        tree=build_tree(channels, labels),
        channels={ch.id: ch for ch in channels},
        channelOrder=[ch.id for ch in channels],   # 供 step(±1)
    )
    return cat
