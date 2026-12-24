# -*- coding: utf-8 -*-
"""数据模型：严格对齐 3.3 catalog schema 与 2.3 probe 证据字段。"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict


@dataclass
class Stream:
    """3.2 / 3.3：主 / 备地址 + priority，换源只发生在终端 fail 态。"""
    url: str
    codec: str = "MP3"
    bitrateKbps: int = 128
    priority: int = 0
    hls: bool = False

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class ProbeEvidence:
    """2.3 证据字段：ttfbMs / firstFrameMs / rmsDb / silentRatio / checkedAt / checks / grade。"""
    ttfbMs: int = 0
    firstFrameMs: int = 0
    rmsDb: float = -60.0
    peakDb: float = -60.0
    silentRatio: float = 1.0
    checks: int = 0
    grade: str = "reject"        # pass / degraded / reject
    checkedAt: str = ""
    consecutiveFailures: int = 0

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class Candidate:
    """Collector 输出的候选池条目（抓取阶段只做格式归一，不做有效性判断）。"""
    id: str                       # 稳定 ID：URL 路径 slug 或归一化 URL 哈希
    name: str
    url: str                      # 归一化后的主地址
    province: str = ""            # 省份 / 地区（三级维度第一级）
    category: str = ""            # 台别类别（三级维度第二级）
    freqMHz: float | None = None  # 真实 FM 优先；None 表示待虚拟补齐
    freqVirtual: bool = False
    optUrls: list[str] = field(default_factory=list)   # Opt 备源线索
    domainClass: str = ""         # 5 类域名，供 10.5 分层抽样
    amsw: bool = False             # 17 条 AM / SW 标记（源头剔除，不进候选池）
    shortLabel: str | None = None  # 补充源可选显式短标签；空则由名称自动截取

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class Channel:
    """3.3 channels[id]：叶子即完整可播对象，播放器只读 current。"""
    id: str
    name: str
    shortLabel: str
    program: str | None = None
    favicon: str | None = None
    freqMHz: float = 88.0
    path: list[str] = field(default_factory=list)   # [一级id, 二级id, 频道id]
    order: int = 0
    streams: list[Stream] = field(default_factory=list)
    probe: ProbeEvidence | None = None

    def to_json(self) -> dict:
        return {
            "id": self.id, "name": self.name, "shortLabel": self.shortLabel,
            "program": self.program, "favicon": self.favicon,
            "freqMHz": self.freqMHz, "path": list(self.path), "order": self.order,
            "streams": [s.to_json() for s in self.streams],
            "probe": self.probe.to_json() if self.probe else None,
        }


@dataclass
class TreeNode:
    """3.1 tree 深度 3：一级 → 二级 → 频道 id 列表；向下刷新、不建反向指针。"""
    id: str
    label: str
    shortLabel: str
    children: list["TreeNode"] = field(default_factory=list)
    channels: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        d = {"id": self.id, "label": self.label, "shortLabel": self.shortLabel}
        if self.children:
            d["children"] = [c.to_json() for c in self.children]
        if self.channels:
            d["channels"] = list(self.channels)
        return d


@dataclass
class Catalog:
    """3.3 radio-catalog/v1 定版 schema，不新增字段。"""
    schema: str = "radio-catalog/v1"
    generatedAt: str = ""
    source: str = "radio1.m3u"
    dial: dict = field(default_factory=lambda: {"minMHz": 88, "maxMHz": 108})
    tree: list[TreeNode] = field(default_factory=list)
    channels: dict[str, Channel] = field(default_factory=dict)
    channelOrder: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            "schema": self.schema, "generatedAt": self.generatedAt, "source": self.source,
            "dial": dict(self.dial),
            "tree": [n.to_json() for n in self.tree],
            "channels": {k: v.to_json() for k, v in self.channels.items()},
            "channelOrder": list(self.channelOrder),
        }


@dataclass
class Latest:
    """3.4 / 11.4 latest 指针：{version,catalog,updatedAt,checkType}；每日只刷 updatedAt，不递增 version。"""
    version: str = ""
    catalog: str = ""
    updatedAt: str = ""
    checkType: str = "daily"

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class ProbeReport:
    """4.2 检测报告（随版本产物同批归档）。"""
    generatedAt: str = ""
    mode: str = ""                # sample / full / daily / weekly
    sourceSha: str = ""
    total: int = 0
    passed: int = 0
    degraded: int = 0
    rejected: int = 0
    fallbackUsed: bool = False     # 11.3 断供兜底是否启用
    details: list[dict] = field(default_factory=list)

    def to_json(self) -> dict:
        return asdict(self)
