# 云端定时任务说明

定时任务定义已迁至仓库根目录 **`.github/workflows/`**（2026-12-23 迁移），由 GitHub Actions 直接识别与执行；
本目录仅保留说明文件。对应规范 4 第 10.3 / 11.2 / 11.4 章调度形态定案：

| 工作流 | 触发（cron UTC / 北京时间） | 动作 |
|---|---|---|
| `.github/workflows/01_source_gate.yml` | 每日 03:17 UTC（11:17） | Gitee `pushed_at` / commit SHA 变更检测门控，仅 SHA 变化才重跑 Collector → Mapper；不写产物 |
| `.github/workflows/02_daily_light.yml` | 每日 04:23 UTC（12:23） | 已入选 260 条连通性 + 5s 短时声音采样，只刷新 `latest.updatedAt`（沿用当前 version，不生成新版本产物），提交回 `main` |
| `.github/workflows/03_weekly_deep.yml` | 每周一 05:41 UTC（13:41） | 完整 2.1 / 2.2 阈值 + 全量五段流水线，生成 `radio-catalog.vYYYYMMDD.json` / `report-vYYYYMMDD.json` / `latest` 并提交回 `main` |

说明：
- **明确不做每日定时抓取 m3u 清单**（11.2）：上游约 2.5 年未更新，每日抓取是无效功；每日任务只是复检与刷新 latest。
- 三个工作流均可 `workflow_dispatch` 手动触发（GitHub Actions 页面或 API）。
- 正式源分支为 `main`（`https://raw.githubusercontent.com/woo123cn/radio/main/latest`）；每次提交 `main` 后工作流会把同一提交强制同步到 `radio_cloud` 分支作兼容镜像。
- 推送回仓库使用 Actions 内置 `GITHUB_TOKEN`（工作流已声明 `permissions: contents: write`），无需 PAT。
- 可选 secrets：`RADIO_GITEE_TOKEN`（Gitee 门控，公开仓库可匿名留空）、`RADIO_UPLOAD_TOKEN`（资料库归档上传，`UPLOAD_ENDPOINT` 未配置时自动降级只写仓库）。
- 原 `schedules/*.yml` 因不在 `.github/workflows/` 且位于非默认分支从未被 GitHub 识别，已删除并在 `.github/workflows/` 重建。
