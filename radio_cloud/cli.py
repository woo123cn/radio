# -*- coding: utf-8 -*-
"""命令行入口：sample / full / daily / weekly / gate / validate。

本轮只交付源码，不执行流水线；实际抓取 / 检测由用户在云端定时任务中触发。
"""
from __future__ import annotations

import argparse
import json
import sys

from . import collector, config as C, pipeline, schema


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="radio-cloud", description="云端构建流水线")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("sample", "full", "daily", "weekly", "gate", "validate"):
        sub.add_parser(name)
    args = p.parse_args(argv)

    if args.cmd == "gate":
        _, state = collector.collect()
        print(json.dumps(state, ensure_ascii=False, indent=2))
    elif args.cmd == "sample":
        r = pipeline.run_sample()
        print(json.dumps({"sample": r["sample"], "kept": r["kept"],
                          "validation": r["validation"]}, ensure_ascii=False, indent=2))
    elif args.cmd == "full":
        r = pipeline.run_full()
        print(json.dumps(r.get("publish", {}), ensure_ascii=False, indent=2))
    elif args.cmd == "daily":
        r = pipeline.run_daily()
        print(json.dumps(r.get("publish", {}), ensure_ascii=False, indent=2))
    elif args.cmd == "weekly":
        r = pipeline.run_weekly()
        print(json.dumps(r.get("publish", {}), ensure_ascii=False, indent=2))
    elif args.cmd == "validate":
        # 校验最近一份本地过程草稿（不生成新产物）
        files = sorted(C.PATHS.drafts.glob("radio-catalog.*.json"), reverse=True)
        if not files:
            print("无本地草稿可校验")
            return 1
        data = json.loads(files[0].read_text(encoding="utf-8"))
        print(json.dumps({"schema": data.get("schema"), "file": files[0].name},
                         ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
