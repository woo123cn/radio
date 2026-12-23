# -*- coding: utf-8 -*-
"""Publisher（3.4 / 4.2 / 10.5 / 11.4）：
4.2 七项校验 → radio-catalog.vN.json + latest 指针 + 检测报告 → 双轨托管：
GitHub woo123cn/radio 的 main 分支 raw 为客户端正式源（免鉴权 GET；radio_cloud 分支保留为兼容镜像），
资料库「收音机」目录 92BP73ry9HUBLkcKOxs9AP 为归档留痕；两轨同步失败时
以 GitHub raw 为准并记录告警，不阻塞产物发布。
版本化产物按周 / 实际变更生成，latest 由每日检测刷新（只刷 updatedAt，不递增 version）。
"""
from __future__ import annotations

import json
from pathlib import Path

from . import config as C
from .http import request
from .models import Catalog, Latest, ProbeReport
from .schema import assert_valid, dumps
from .util import utc_now_iso

ROOT = Path(".")                 # 仓库根目录：正式源产物（latest / 版本化 catalog / 检测报告）随源码提交


def _write(path, text: str) -> str:
    C.PATHS.ensure()
    path.write_text(text, encoding="utf-8")
    return str(path)


def _read_current_latest() -> dict:
    """读取仓库当前 latest（根目录优先，其次本地草稿目录），用于每日刷新沿用 version / catalog。"""
    for p in (ROOT / "latest", C.PATHS.drafts / "latest"):
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("version"):
                    return data
            except ValueError:
                continue
    return {}


def write_drafts(catalog: Catalog, report: ProbeReport, version: str) -> dict:
    """本地过程草稿（10.5：本地仅留过程草稿、不算交付形态）。"""
    assert_valid(catalog)                 # 4.2 七项校验
    name = f"radio-catalog.{version}.json"
    p1 = _write(C.PATHS.drafts / name, dumps(catalog.to_json()))
    p2 = _write(C.PATHS.reports / f"report-{version}.json", dumps(report.to_json()))
    return {"catalog": p1, "report": p2}


def refresh_latest(version: str = "", *, check_type: str = "daily", catalog: str = "") -> Latest:
    """3.4 / 11.4 latest 指针由每日检测结果刷新（只更新 updatedAt，不递增 version、不生成新版本产物）。

    version 留空（每日轻量路径）时沿用仓库当前 latest 的 version 与 catalog 文件名；
    同时写入 runtime/drafts/latest 与仓库根 latest（正式源，随工作流提交回仓库）。
    """
    if not version:
        cur = _read_current_latest()
        version = str(cur.get("version") or "draft")
        catalog = str(cur.get("catalog") or f"radio-catalog.{version}.json")
    if not catalog:
        catalog = f"radio-catalog.{version}.json"
    latest = Latest(version=version, catalog=catalog,
                    updatedAt=utc_now_iso(), checkType=check_type)
    text = dumps(latest.to_json())
    _write(C.PATHS.drafts / "latest", text)
    _write(ROOT / "latest", text)
    return latest


def version_for(mode: str, *, changed: bool = False) -> str:
    """11.4 版本化产物按周 / 实际变更生成，不因每日而每天出新版。"""
    stamp = utc_now_iso()[:10].replace("-", "")
    return f"v{stamp}" if mode in ("weekly", "full") or changed else "draft"


def archive(catalog: Catalog, report: ProbeReport, version: str, *,
            check_type: str = "weekly") -> dict:
    """10.5 定案：产物 + latest + 检测报告同批归档到「收音机」目录，
    parent_id 指向 92BP73ry9HUBLkcKOxs9AP。

    正式源：版本化 catalog 与检测报告同时写入仓库根目录（供 GitHub raw 直读）。
    待提供参数（UPLOAD_ENDPOINT / UPLOAD_HEADERS / UPLOAD_BODY_TEMPLATE）为空时
    由 is_configured 守卫降级：只写本地过程草稿、不发起上传。
    """
    drafts = write_drafts(catalog, report, version)
    _write(ROOT / f"radio-catalog.{version}.json",
           Path(drafts["catalog"]).read_text(encoding="utf-8"))
    _write(ROOT / f"report-{version}.json",
           Path(drafts["report"]).read_text(encoding="utf-8"))
    latest = refresh_latest(version, check_type=check_type,
                            catalog=f"radio-catalog.{version}.json")
    result = {"drafts": drafts, "latest": latest.to_json(), "uploaded": False,
              "parentId": C.CATALOG_PARENT_ID}
    if not C.is_configured(C.UPLOAD_ENDPOINT):
        result["reason"] = "待提供：上传 endpoint / 请求头 / 请求体，本轮不执行上传"
        return result
    body = C.UPLOAD_BODY_TEMPLATE or dumps({
        "parent_id": C.CATALOG_PARENT_ID,
        "space_id": C.CATALOG_SPACE_ID,
        "name": f"radio-catalog.{version}.json",
        "content": catalog.to_json(),
        "report": report.to_json(),
        "latest": latest.to_json(),
    })
    resp, _ = request(C.UPLOAD_ENDPOINT, headers=C.UPLOAD_HEADERS, body=body)
    if resp is not None:
        resp.close()
    result["uploaded"] = resp is not None
    return result


def publish(catalog: Catalog, report: ProbeReport, *, mode: str = "weekly",
            changed: bool = False) -> dict:
    version = version_for(mode, changed=changed)
    if mode in ("daily", "light"):
        return {"latest": refresh_latest("", check_type="daily").to_json(),
                "note": "每日轻量只刷新 latest（沿用当前 version），不生成新版本产物（11.4）"}
    return archive(catalog, report, version,
                   check_type="weekly" if mode == "weekly" else mode)
