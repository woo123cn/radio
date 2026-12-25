# radio-cloud · 云端构建流水线源码

与 `radio-app/`（Android 客户端）并列的云端工程。实现依据：**云端构建规范文档**
（`云端构建规范文档.html`，做实归档版 v2 / 第 1–11 章）。

> 双轨托管定案（3.4）：GitHub `woo123cn/radio` 的 `main` 分支 raw 为客户端**正式源**（`radio_cloud` 分支保留为兼容镜像，由工作流同步），
> 资料库「收音机」目录 `92BP73ry9HUBLkcKOxs9AP` 为**归档留痕**；两轨同步失败时以 GitHub raw 为准并记录告警。
> `latest` 指针格式 `{version,catalog,updatedAt,checkType}`，每日检测只刷新 `updatedAt`、不递增 `version`，
> 客户端按 `version` 比对，相同则不重复下载；发布前执行 4.2 **七项校验**（含 `order` / `channelOrder` 一致性）。
>
> 产物目录随源码交付：`latest`、`radio-catalog.v20261222.json`、`report-v20261222.json`、`build-summary.json`。

## 与规范章节的对应

| 模块 | 规范依据 |
|---|---|
| `radio_cloud/config.py` | 2.1 阈值、3.2 频率、10.1 硬约束、10.5 / 11.4 调度口径 |
| `radio_cloud/collector.py` | 1.2 / 3.2 / 10.2 / 11.2 / 11.3（门控、去重、AM/SW、FM、Opt、快照、断供兜底） |
| `radio_cloud/prober.py` | 2.1 / 2.2 / 2.3 / 11.4（TTFB、首帧、PCM RMS、硬失败清单、deep/light 口径） |
| `radio_cloud/grader.py` | 2.1 / 2.3 / 10.2（pass/degraded/reject、连续失败剔除、备用流） |
| `radio_cloud/mapper.py` | 3.1 / 3.2 / 3.3 / 10.4（三级树、稳定 ID、freqMHz、streams[]、channelOrder） |
| `radio_cloud/publisher.py` | 3.4 / 4.2 / 10.5 / 11.4（七项校验、版本化产物、latest、检测报告、双轨托管） |
| `radio_cloud/pipeline.py` | 10.3 / 10.5 / 11.2（先小样本再全量、每日轻量、每周深度） |
| `scripts/small_sample.py` | 10.5（30 条分层抽样 + 六项通过条件） |
| `.github/workflows/` | 10.3 / 11.2（SHA 门控、每日轻量、每周深度的 GitHub Actions 定时任务，已启用） |

## 目录

```
radio-cloud/
├── config.example.env         待提供参数样例
├── radio-supplement.json      补充源清单（与主清单合并去重，仓库根目录）
├── pyproject.toml            打包配置
├── requirements.txt
├── radio_cloud/
│   ├── config.py              参数集中登记表（待提供项全部留空并注释）
│   ├── models.py             3.3 schema 数据模型
│   ├── util.py               归一化 / slug / FM 解析 / 限速重试
│   ├── schema.py              radio-catalog/v1 + 4.2 七项校验
│   ├── collector.py          Collector
│   ├── prober.py             Prober
│   ├── grader.py             Grader
│   ├── mapper.py             Mapper
│   ├── publisher.py          Publisher
│   ├── pipeline.py           五段编排
│   └── cli.py                命令行入口
├── .github/workflows/        GitHub Actions 定时任务（source gate / daily light / weekly deep）
├── scripts/small_sample.py   30 条分层抽样
└── schedules/README.md       调度说明（原 yml 已迁至 .github/workflows/）
```

## 可选参数（集中在 `radio_cloud/config.py`）

2026-12-23 定案（用户确认）：**取消资料库上传归档**，产物只落 GitHub 仓库（正式源 `main`），
定时调度由仓库内 `.github/workflows` 承担。原 `UPLOAD_ENDPOINT` / `UPLOAD_HEADERS` /
`UPLOAD_BODY_TEMPLATE` / `UPLOAD_TOKEN_ENV` 与 `SCHEDULE_PLATFORM` / `SCHEDULE_PROJECT` 已整体移除，
`archive()` 不再有上传分支。

- **Gitee 门控 API**：`GITEE_API_BASE` / `GITEE_TOKEN_ENV`（公开仓库可匿名，留空即用默认基址匿名请求）。

已定案常量（阈值、schema、260 条口径等）在 `config.py` 的 B 段按规范写死，
不随实测再定。ffmpeg / ffprobe 通过 `shutil.which` 自动探测，不硬编码路径。

## 补充源清单（radio-supplement.json）

主清单（Gitee `hz805568/radio` 的 `radio1.m3u`）不便改动时，在仓库根目录 `radio-supplement.json`
维护补充源：`Collector.collect()` 在解析主清单（或断供快照）后调用 `merge_supplement()`，
按归一化 URL 去重合并，再与主清单候选一起走 `Probe → Grader → Mapper → Publisher`。
补充条目只做格式归一，不跳过检测；`sample / full / daily / weekly / gate` 全部生效，
不修改上游清单、`catalog schema` 与 `source: radio1.m3u` 字段。补充文件缺失或格式错误时自动忽略，
不影响主清单与 11.3 断供兜底。`collector_stats.json` 追加 `merged_total` / `supplement_added`，
`source_state.json` 追加 `supplementAdded` 便于对账。

条目字段：`name`（客户端按名称关键词归类，音乐台名称须含「音乐」）/ `shortLabel`（可选，≤8 字）/
`province` / `category` / `freqMHz` / `url`（主源）/ `optUrls`（备源列表，按顺序挂入 `streams[]` 低优先级）。

当前条目：上海动感101音乐广播 FM101.7（蜻蜓 id=274，主源 HLS + .ts HLS / MP3 两条备源）、
CGTN Radio FM91.5（官方 sk.cri.cn/am846.m3u8）、CRI 世界华声（官方 sk.cri.cn/hxfh.m3u8）、
怀旧金曲（网络音乐源，蜻蜓 id=5022038，非官方；主源走蜻蜓 HLS `ls.qingting.fm/live/5022038/64k.m3u8?format=aac`（纯音频 ADTS AAC 分片），`ls-hw` 同源 HLS 与两条 `lhttp` MP3 直连作备源，低优先级）。

2026-12-25 新增顶层 `overrides` 数组：按 `url` 匹配主清单或补充条目，只覆盖 `name` / `shortLabel` /
`optUrls`（不改 URL、ID 与检测口径）。当前用于去掉 CRI 三条的 `(Opt-2)` 后缀、修正被截断的短标签
（`CRI 环球资讯广播 FM90.5` / `CRI 中文环球广播` / `CRI 南海之声`）。`Collector.merge_supplement()` 合并后调用
`apply_overrides()`，规则写进 `load_overrides()` / `apply_overrides()`。

## 运行方式（拿到参数、装好 ffmpeg 后）

```bash
pip install -e .
python -m radio_cloud.cli sample     # 10.5 先小样本验证（30 条分层抽样）
python -m radio_cloud.cli full       # 小样本通过后对 260 条全量实测
python -m radio_cloud.cli daily     # 11.2 每日轻量复检（连通性 + 短时声音采样）
python -m radio_cloud.cli weekly    # 11.2 每周深度复检（完整阈值 + 五段流水线）
python -m radio_cloud.cli gate      # 11.2 pushed_at / commit SHA 门控检查
```

`sample` 阶段不写 `latest`、不覆盖正式产物（10.3）；
版本化产物按周 / 实际变更生成，`latest` 由每日检测刷新（11.4）。

## 边界

- 只在自有云端检测与筛选，产物只含可播 URL + 元数据，不转播、不分发原始流（1.3）。
- 央广系 Gist、`lsongdev/web-radio.csv`、开源社区清单只作校验 / 方法论参考，
  以及 11.3 断供兜底，不进正式 JSON 主源（1.1 / 10.5）。
- `freqMHz` 仅作视觉刻度值，不承载选台，不生成 MHz 跳台索引（3.1 / 9 / 10.1）。
- 客户端如何拉取 JSON、本地缓存与 Media3 换源属**主程序构建规范文档**，不在本工程。
