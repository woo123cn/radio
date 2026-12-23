# -*- coding: utf-8 -*-
"""============================================================================
配置集中登记表 —— 与客户端 RemoteContract.kt 同构
============================================================================
用户约定（2026-12-20）：「生产时先写代码，地址、请求头、请求体留空并注释，
项目接近收尾时我再提供」。

本文件分两类：
  A. 待提供参数（外部地址 / 凭据 / 请求头 / 请求体）—— 一律留空并注释，
     未配置时由 is_configured() 守卫降级，不发起请求、不上传产物。
  B. 已定案常量（文档 4 第 1–11 章硬约束）—— 按规范写死，不随实测再定。

待提供项（收尾时提供后按实际内容匹配代码）：
  ① 资料库产物归档：上传 endpoint / 鉴权头 / 请求体格式（10.5 归档形态）
  ② Gitee 门控 API：可选 token 与自定义 API 基址（公开仓库可匿名）
  ③ 云端定时任务平台相关变量（schedules/ 下各 yml 引用）
============================================================================"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


# ---------------------------------------------------------------------------
# A. 待提供参数 —— 全部留空并注释；不得在此处臆造地址、请求头或请求体
# ---------------------------------------------------------------------------

# ---- ① 资料库产物归档（10.5 定案：radio-catalog.vN.json + latest + 检测报告同批） ----
# 待提供：产物上传 endpoint（Publisher 归档用）
UPLOAD_ENDPOINT: str = ""
# 待提供：上传请求头（鉴权等），按给定键值对原样组装
UPLOAD_HEADERS: dict[str, str] = {}
# 待提供：上传请求体模板 / 字段映射（拿到实际格式后再落实解析）
UPLOAD_BODY_TEMPLATE: str = ""
# 待提供：上传凭据（token / 密钥），建议走环境变量而非写入源码
UPLOAD_TOKEN_ENV: str = ""

# ---- ② Gitee 门控 API（11.2：pushed_at / commit SHA 变更检测） ----
# 待提供：Gitee API 基址，留空则用公开默认地址（仅门控用，可匿名）
GITEE_API_BASE: str = ""
# 待提供：Gitee 访问令牌（公开仓库可读，留空即匿名请求）
GITEE_TOKEN_ENV: str = ""

# ---- ③ 云端定时任务平台 ----
# 待提供：产物归档目录的 parent_id 已定案（见 B 段），其余平台变量留空
SCHEDULE_PLATFORM: str = ""
# 待提供：定时任务所在的仓库 / 项目标识（schedules/ 下 yml 引用）
SCHEDULE_PROJECT: str = ""


def is_configured(value: str) -> bool:
    """统一守卫：参数未提供时不得发起请求 / 上传产物（对标 RemoteContract.isConfigured）。"""
    return bool(value and value.strip())


def env(name: str) -> str:
    """读取环境变量；未设置返回空串，由 is_configured 守卫接管降级。"""
    return os.environ.get(name, "") if name else ""


# ---------------------------------------------------------------------------
# B. 已定案常量（文档 4 第 1–11 章硬约束，不随实测再定）
# ---------------------------------------------------------------------------

SCHEMA_NAME = "radio-catalog/v1"          # 3.3 catalog schema（定案）
SOURCE_NAME = "radio1.m3u"                # 1.1 主清单文件名
GITEE_REPO = "hz805568/radio"             # 1.1 主清单仓库
M3U_PATH = "radio1.m3u"                   # 1.1 主清单路径
GITEE_DEFAULT_API = "https://gitee.com/api/v5"   # 公开默认基址，可被待提供参数覆盖

CATALOG_PARENT_ID = "92BP73ry9HUBLkcKOxs9AP"    # 10.5 收音机目录（产物归档留痕 parent_id）
CATALOG_SPACE_ID = "AuBX63URLDuthCSJJ5h0MP"     # 4.2 空间

# 3.4 双轨托管定案：GitHub raw 为客户端正式源，资料库「收音机」目录仅归档留痕。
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
    """过程草稿 / 快照 / 产物的本地目录；正式源推 GitHub raw、资料库归档留痕（3.4）。"""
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


def upload_token() -> str:
    return env(UPLOAD_TOKEN_ENV)


def gitee_token() -> str:
    return env(GITEE_TOKEN_ENV)
