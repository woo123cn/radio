# -*- coding: utf-8 -*-
"""============================================================================
配置集中登记表 —— 与客户端 RemoteContract.kt 同构
============================================================================
用户约定（2026-12-20）：「生产时先写代码，地址、请求头、请求体留空并注释，
项目接近收尾时我再提供」。

2026-12-23 定案（用户确认，不做资料库上传）：
  原 ① 资料库产物归档参数（UPLOAD_ENDPOINT / UPLOAD_HEADERS / UPLOAD_BODY_TEMPLATE /
  UPLOAD_TOKEN_ENV / upload_token()）与 ③ 定时任务平台变量（SCHEDULE_PLATFORM /
  SCHEDULE_PROJECT）已整体移除；产物只落 GitHub 仓库（正式源 main），
  定时调度由仓库内 .github/workflows 承担，不再有资料库上传分支。

本文件分两类：
  A. 可选参数（外部地址 / 凭据）—— 留空走默认或匿名，由 is_configured() 判断。
  B. 已定案常量（文档 4 第 1–11 章硬约束）—— 按规范写死，不随实测再定。

可选参数：
  ② Gitee 门控 API：可选 token 与自定义 API 基址（公开仓库可匿名）
============================================================================"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


# ---------------------------------------------------------------------------
# A. 可选参数 —— 留空走默认或匿名；不得在此处臆造地址、请求头或请求体
# ---------------------------------------------------------------------------

# ---- ② Gitee 门控 API（11.2：pushed_at / commit SHA 变更检测） ----
# 待提供：Gitee API 基址，留空则用公开默认地址（仅门控用，可匿名）
GITEE_API_BASE: str = ""
# 待提供：Gitee 访问令牌（公开仓库可读，留空即匿名请求）
GITEE_TOKEN_ENV: str = ""


def is_configured(value: str) -> bool:
    """统一守卫：参数未提供时不得发起请求（对标 RemoteContract.isConfigured）。"""
    return bool(value and value.strip())


def env(name: str) -> str:
    """读取环境变量；未设置返回空串，由 is_configured 守卫接管降级。"""
    return os.environ.get(name, "") if name else ""


# ---------------------------------------------------------------------------
# B. 已定案常量（文档 4 第 1–11 章硬约束，不随实测再定）
# ---------------------------------------------------------------------------

SCHEMA_NAME = "radio-catalog/v1"          # 3.3 catalog schema（定案）
SOURCE_NAME = "radio1.m3u"                # 1.1 主清单文件名
# 补充源清单（2026-12-24 定案）：仓库根目录人工维护的 JSON，Collector 与主清单合并去重，
# 与主清单同口径走 Probe → Grader → Mapper → Publisher；不改变上游 radio1.m3u 与 catalog schema。
SUPPLEMENT_FILENAME = "radio-supplement.json"
SUPPLEMENT_PATH = Path(__file__).resolve().parent.parent / SUPPLEMENT_FILENAME
GITEE_REPO = "hz805568/radio"             # 1.1 主清单仓库
M3U_PATH = "radio1.m3u"                   # 1.1 主清单路径
GITEE_DEFAULT_API = "https://gitee.com/api/v5"   # 公开默认基址，可被待提供参数覆盖

CATALOG_PARENT_ID = "92BP73ry9HUBLkcKOxs9AP"    # 历史：10.5 资料库「收音机」目录 ID；2026-12-23 起不做上传，仅留档
CATALOG_SPACE_ID = "AuBX63URLDuthCSJJ5h0MP"     # 历史：4.2 空间 ID；同上

# 3.4 托管定案：GitHub raw 为客户端唯一正式源；2026-12-23 起取消资料库上传（不做归档留痕）。
CATALOG_GITHUB_OWNER = "woo123cn"
CATALOG_GITHUB_REPO = "radio"
CATALOG_GITHUB_BRANCH = "main"       # 2026-12-23 起正式源为 main；radio_cloud 分支保留为兼容镜像
CATALOG_RAW_BASE = (f"https://raw.githubusercontent.com/"
                    f"{CATALOG_GITHUB_OWNER}/{CATALOG_GITHUB_REPO}/{CATALOG_GITHUB_BRANCH}")
LATEST_FILENAME = "latest"
LATEST_CHECK_TYPE = "daily"                     # 每日检测只刷 updatedAt，不递增 version

# 3.2 / 3.3 频率与候选池
DIAL_MIN_MHZ = 88.0
DIAL_MAX_MHZ = 108.0
FM_PARSE_MIN_MHZ = 87.0                        # 3.2 名称扩展解析校验区间
FM_PARSE_MAX_MHZ = 108.0
CANDIDATE_POOL_SIZE = 260                       # 1.1 / 10.1 剔除 17 条 AM/SW 后固定口径
RAW_ENTRY_COUNT = 277                           # 11.1 原始 #EXTINF 条数
AM_SW_REMOVED = 17                              # 16 AM + 1 SW

# 2.1 缓冲时间阈值（定案，写死进 Prober / Grader）
BUFFER_PASS_MS = 3000
BUFFER_DEGRADED_MS = 6000
PROBE_SAMPLES = 3                               # 3 次不同时段取中位数
PCM_SECONDS_MIN = 20                             # 20–30s 解码 s16le PCM
PCM_SECONDS_MAX = 30
PCM_FRAME_MS = 200                               # 按 200ms 帧算 RMS / 峰值

# 2.1 声音阈值
VOICED_FRAME_RATIO_MIN = 0.80                   # 有声帧占比 ≥80%
RMS_DBFS_MIN = -45.0                             # 平均 RMS > -45dBFS
PEAK_DBFS_MIN = -20.0                            # 峰值 > -20dBFS
FULL_SILENCE_DBFS = -50.0                        # 全程低于 -50dBFS 判无声

# 2.3 / 11.4 复检口径
CONSECUTIVE_FAIL_LIMIT = 3                       # 连续失败自动剔除并触发备用源
DAILY_LIGHT_PCM_SECONDS = 5                     # 每日轻量：短时声音采样（非 20–30s 全套）
SAMPLE_SIZE = 30                                 # 10.5 小样本 30 条分层抽样
SAMPLE_DOMAIN_CLASSES = 5                        # 5 类域名
MAX_CATALOG_BYTES = 2 * 1024 * 1024              # 4.2 体积上限（默认 2MB，可按渠道定）

# 10.2 / 11.2 调度
TREE_DEPTH = 3                                   # 省份/地区 → 台别类别 → 频道
SHORT_LABEL_MAX = 8                              # ≤6–8 字、不换行、无 emoji / 控制字符
PUBLISH_VERSION_POLICY = "weekly_or_on_change"  # 11.4 版本产物按周/实际变更生成


@dataclass(frozen=True)
class Paths:
    """过程草稿 / 快照 / 产物的本地目录；正式源推 GitHub raw，不做资料库上传（2026-12-23 定案）。"""
    base: Path = field(default_factory=lambda: Path("runtime"))
    snapshots: Path = field(default_factory=lambda: Path("runtime/snapshots"))
    candidates: Path = field(default_factory=lambda: Path("runtime/candidates"))
    evidence: Path = field(default_factory=lambda: Path("runtime/evidence"))
    drafts: Path = field(default_factory=lambda: Path("runtime/drafts"))
    reports: Path = field(default_factory=lambda: Path("runtime/reports"))

    def ensure(self) -> None:
        for p in (self.base, self.snapshots, self.candidates, self.evidence,
                  self.drafts, self.reports):
            p.mkdir(parents=True, exist_ok=True)


PATHS = Paths()


def ffmpeg_bin() -> str:
    """自动探测 ffmpeg / ffprobe；无外部命令时由调用方降级（不硬编码路径）。"""
    return shutil.which("ffmpeg") or ""


def ffprobe_bin() -> str:
    return shutil.which("ffprobe") or ""


def gitee_api_base() -> str:
    return GITEE_API_BASE.strip() or GITEE_DEFAULT_API


def gitee_token() -> str:
    return env(GITEE_TOKEN_ENV)
