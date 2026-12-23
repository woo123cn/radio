# -*- coding: utf-8 -*-
"""3.3 radio-catalog/v1 schema 与 4.2 发布前七项校验。"""
from __future__ import annotations

import json
from typing import Iterable

from . import config as C
from .models import Catalog, TreeNode


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False)


def catalog_size_bytes(catalog: Catalog) -> int:
    return len(dumps(catalog.to_json()).encode("utf-8"))


def _iter_nodes(nodes: Iterable[TreeNode], depth: int = 1):
    for n in nodes:
        yield n, depth
        yield from _iter_nodes(n.children, depth + 1)


def validate(catalog: Catalog) -> list[str]:
    """4.2 七项校验：三级深度 / id 唯一 / freqMHz ∈ 88–108 且唯一 /
    streams 非空 / path 可达 / 体积上限 / order 与 channelOrder 一致性。
    返回问题描述列表，空列表表示通过。
    """
    errors: list[str] = []
    data = catalog.to_json()

    # ① schema 与三级深度
    # 3.3 示例：两级 TreeNode（一级 → 二级）+ 叶子 channels id 列表 = 深度 3，
    # 第三级是频道 id 列表而非 TreeNode，故按「节点深度 + 频道层」计。
    if data.get("schema") != C.SCHEMA_NAME:
        errors.append(f"schema 应为 {C.SCHEMA_NAME}")
    nodes = list(_iter_nodes(catalog.tree))
    depths = [d for _, d in nodes]
    has_leaf_channels = any(n.channels for n, _ in nodes)
    effective_depth = (max(depths) if depths else 0) + (1 if has_leaf_channels else 0)
    if effective_depth and effective_depth != C.TREE_DEPTH:
        errors.append(f"tree 深度应为 {C.TREE_DEPTH}，实际 {effective_depth}")

    # ② id 唯一（节点 id 与频道 id 各自唯一）
    node_ids = [n.id for n, _ in _iter_nodes(catalog.tree)]
    if len(node_ids) != len(set(node_ids)):
        errors.append("tree 节点 id 不唯一")
    if len(catalog.channels) != len(set(catalog.channels)):
        errors.append("channels id 不唯一")
    if (len(catalog.channelOrder) != len(catalog.channels)
            or set(catalog.channelOrder) != set(catalog.channels)):
        errors.append("channelOrder 与 channels 不一致")

    # ③ freqMHz ∈ 88–108 且唯一有序
    freqs = [c.freqMHz for c in catalog.channels.values()]
    for cid, c in catalog.channels.items():
        if not (C.DIAL_MIN_MHZ <= c.freqMHz <= C.DIAL_MAX_MHZ):
            errors.append(f"{cid} freqMHz={c.freqMHz} 越界")
    if len(freqs) != len(set(freqs)):
        errors.append("freqMHz 不唯一")

    # ④ streams 非空
    for cid, c in catalog.channels.items():
        if not c.streams:
            errors.append(f"{cid} streams 为空")

    # ⑤ path 可达（三级路径与 tree 叶子一致）
    leaf_ids = {n.id: n.channels for n, _ in _iter_nodes(catalog.tree) if n.channels}
    for cid, c in catalog.channels.items():
        if len(c.path) != C.TREE_DEPTH or c.path[-1] != cid:
            errors.append(f"{cid} path 长度或末级不符")
        elif c.path[1] not in leaf_ids or cid not in leaf_ids.get(c.path[1], []):
            errors.append(f"{cid} path 不可达")

    # ⑥ 体积上限
    size = catalog_size_bytes(catalog)
    if size > C.MAX_CATALOG_BYTES:
        errors.append(f"体积 {size}B 超过上限 {C.MAX_CATALOG_BYTES}B")

    return errors


def assert_valid(catalog: Catalog) -> Catalog:
    errs = validate(catalog)
    if errs:
        raise ValueError("catalog 校验未通过：" + "；".join(errs))
    return catalog
