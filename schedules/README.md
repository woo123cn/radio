# 云端定时任务定义

对应文档 4 第 10.3 / 11.2 章调度形态定案：

| 任务 | 触发 | 动作 |
|---|---|---|
| `01_source_gate.yml` | 事件 / 定时门控（非每日抓 m3u） | Gitee `pushed_at` / commit SHA 变更检测，仅 SHA 变化才重跑 Collector → Mapper |
| `02_daily_light.yml` | 每日 | 已入选 260 条连通性 + 短时声音采样，增量更新 catalog 并刷新 `latest` |
| `03_weekly_deep.yml` | 每周 | 完整 2.1 / 2.2 阈值 + 全量五段流水线，生成版本化产物与检测报告并归档 |

说明：
- **明确不做每日定时抓取 m3u 清单**（11.2）：上游约 2.5 年未更新，每日抓取是无效功。
- 版本化 `radio-catalog.vN.json` 按周 / 实际变更生成，`latest` 由每日检测刷新（11.4）。
- yml 采用 GitHub Actions 风格 cron 表达；`SCHEDULE_PLATFORM` / `SCHEDULE_PROJECT`
  等平台变量在 `radio_cloud/config.py` 与 `config.example.env` 中留空待提供，
  部署时按实际云端平台适配（如 Gitee Go / 云函数 / 自建 cron）。
- 本轮只交付定义文件，**不部署、不执行**。
