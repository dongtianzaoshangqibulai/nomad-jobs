# 游民岗 · 远程 / 数字游民岗位聚合站

一个**零依赖、一个人就能长期低成本维护**的中文远程岗位聚合站：
定时抓取 6 个公开来源的远程岗位 → 统一字段 → 中文分类与地区识别 → 跨来源去重 → 生成纯静态页面；用户按关键词 / 类别 / 地区 / 来源 / 时间筛选，点击卡片直接跳转到原站查看详情并申请。

- 技术栈：仅 Python 3 标准库（`urllib` + `sqlite3` + `http.server`）+ 原生 HTML/CSS/JS；不需要 `pip install`、Node、数据库服务或构建工具。
- 站点形态：纯静态文件（`web/`），本地用内置轻量服务器预览；上线时可放到任意静态托管（见「部署」）。
- 无账号体系、无支付、无追踪脚本、不存储简历，不代投递。

## 在线访问

- **站点**：https://dongtianzaoshangqibulai.github.io/nomad-jobs/
- **仓库**：https://github.com/dongtianzaoshangqibulai/nomad-jobs
- **自动更新**：GitHub Actions 每天 08:00 / 20:00（北京时间）自动抓取并发布；也可以在仓库 Actions 页手动运行「抓取并部署到 GitHub Pages」。

## 当前收录（截至 2026-12-29 20:10 抓取；定时抓取会继续累积，以站点页脚为准）

| 来源 | 方式 | 收录 | 说明 |
|---|---|---|---|
| Remotive | 官方公开 API `/api/remote-jobs` | 10 | 接口目前只返回 10 条；按条款注明来源并回链 |
| Remote OK | 官方公开 JSON API `/api` | 101 | 按条款使用可跟随链接（不加 nofollow）并署名；接口每次返回最新 100 条，历史入库的岗位在 60 天内继续展示 |
| Himalayas | 公开岗位 API `/jobs/api`（游标分页） | 366 | 每轮最多抓 10 页（200 条）；整页无新岗位会提前停止，多轮抓取逐步累积 |
| Working Nomads | 公开 JSON 接口 `/api/exposed_jobs/` | 33（另有 1 条同岗来源） | |
| Jobicy | 公开 API v2 `/api/v2/remote-jobs?count=50` | 99 | 每轮 50 条，多轮累积；按官方要求署名并跳转原站 |
| 电鸭社区 | 官方 RSS `/feed/latest.xml` | 4 | RSS 最新 25 条社区帖，按招聘/接单/合作信号筛选并过滤广告与求助帖 |
| We Work Remotely | — | 未收录 | 站点启用 Cloudflare 人机验证（RSS 与 robots.txt 均返回 403 验证页），按合规原则不绕过 |

共 621 条候选 → 去重合并 8 条 → 导出 **613 个岗位**（其中 296 个带来源标注薪资）。

每个来源的 robots.txt / 条款核查记录见 [`docs/SOURCES.md`](docs/SOURCES.md)；界面实拍保存在本机 `docs/screenshots/` 目录。

## 快速开始

要求：Python 3.10+（当前机器为 3.14）。

```bash
cd /home/shh/Default-Workspace/nomad-jobs

# 1) 抓取全部来源并生成静态数据集（首次约 45 秒；之后增量约 15 秒）
python3 -m nomadjobs fetch

# 2) 启动本地预览（默认 127.0.0.1:8000，可加 --port 8765）
python3 -m nomadjobs serve

# 3) 查看各来源入库与最近抓取状态
python3 -m nomadjobs status
```

打开终端提示的地址即可访问。

### 命令一览

| 命令 | 作用 |
|---|---|
| `python3 -m nomadjobs fetch` | 抓取全部来源 → 写 SQLite → 重新导出 `web/data/jobs.json` |
| `python3 -m nomadjobs fetch --source himalayas` | 只抓指定来源（可重复 `--source`），其余来源数据保留 |
| `python3 -m nomadjobs fetch --himalayas-pages 20 --jobicy-count 100` | 调整本次抓取量 |
| `python3 -m nomadjobs build` | 不联网，仅按当前数据库重建静态数据集 |
| `python3 -m nomadjobs serve --port 8000 --host 127.0.0.1` | 本地静态预览服务器（禁用缓存） |
| `python3 -m nomadjobs status` | 查看库内数量、每个来源最近一次抓取结果与失败原因 |

单个来源失败（超时、403、接口改版）只会记录为失败，不影响其他来源，站点继续使用上一次成功的数据；失败原因会显示在网页页脚的「数据来源与更新」里。

## 功能

- **统一字段**：标题、公司、地点（含国家数压缩展示）、地区、薪资、发布时间、类别、标签、来源、原文链接、投递链接、摘要。
- **中文体验**：中文类别（技术研发 / 设计 / 产品与项目 / 市场与增长 / 销售与商务 / 内容与写作 / 客户支持 / 运营 / 人力资源 / 财务与法务 / 教育 / 医疗健康 / 社区招聘 / 接单 / 其他）与中文地区（全球 / 亚洲 / 中国 / 欧洲 / 北美 / 拉美 / 中东与非洲 / 大洋洲 / 其他 / 未注明）。
- **搜索与筛选**：关键词（标题 / 公司 / 地点 / 类别 / 标签 / 摘要，多词 AND）、类别、地区、来源、发布时间（24 小时 / 7 天 / 30 天）、只看有薪资；支持「最新发布 / 最早发布 / 薪资优先（估算）」排序。
- **筛选条件写入 URL**：如 `?q=python&cat=技术研发&region=亚洲`，可直接分享或刷新保留。
- **跨站去重**：按「规范化公司名 + 规范化职位名」生成去重键；重复岗位保留最早发布的一条，其余来源以「同岗另见 Remote OK」形式附在卡片底部。
- **直达原站**：标题与「查看详情 · 去原站申请」均为可跟随外链（`rel="noopener"`，不加 `nofollow`），满足 Remotive / Remote OK / Jobicy 的回链与署名条款。
- **透明与合规**：页脚列出各来源的最近抓取时间、条数、备注、robots 说明，以及未收录来源（We Work Remotely）的原因。
- **响应式 + 深色模式**：适配手机、平板、桌面；自动跟随系统深浅色。
- **零外链资源**：不加载外部字体、CDN 或统计脚本，国内网络可直接打开。

## 字段统一规则

| 统一字段 | 说明 |
|---|---|
| `title` / `company` | 清洗空白与 HTML 实体 |
| `location` | 来源原文；Himalayas 超过 5 个国家时压缩为「欧洲（52 个国家/地区）」 |
| `regions` | 由地点文本识别的中文地区列表（词边界匹配国家/城市名，支持多地区） |
| `salary` | 结构化薪资格式化为 `$112,000 – $161,000 / 年`、`$23 – $32 / 小时` 等；Remotive 保留原始字符串；电鸭从帖文里保守提取（如 `稿费70元/篇`） |
| `salary_rank` | 折算成美元年薪的上限估算，仅用于「薪资优先」排序（汇率与工时系数为静态近似） |
| `category` | 先看来源分类字段，其次标题，再看标签；规则见 `nomadjobs/normalize.py` |
| `published_at` | 统一为 UTC ISO 8601（秒级） |
| `snippet` | 去 HTML 后的纯文本摘要（约 220 字，不保存全文到前端） |
| `url` / `apply_url` | 原站岗位页 / 投递入口；卡片跳转 `url` |
| `also_on` | 同一岗位在其他来源的链接列表 |

去重键细节：去掉括号符号但**保留括号内的限定词**（如 `(Mexico)`、`(GCP)` 不合并），去除 `remote / full-time / contract / m/f/d / us / uk` 等噪音词，去除公司后缀 `Inc / LLC / Ltd / GmbH` 与标点后做 SHA-1。因此 `Senior Software Engineer (Remote) @ Acme, Inc.` 与 `Senior Software Engineer @ Acme` 会合并，而 `… (Mexico)` 与 `… (Colombia)` 不会。

## 定时抓取（低成本长期维护）

有两套定时机制，互相独立、同一来源规则：

### 1. 本机定时抓取（已安装 systemd 用户定时器）

本机没有安装 `cronie / crontab`（安装需要管理员密码），因此使用系统自带的 **systemd 用户定时器** 实现同样的定时任务，无需 root 密码，且本机已开启 linger（未登录也会运行）：

- 单元文件：`~/.config/systemd/user/nomadjobs-fetch.service` 与 `nomadjobs-fetch.timer`
- 触发时间：每天 **08:00 与 20:00**（本机时区），错过的任务会在下次启动后补跑（`Persistent=true`）
- 实际执行：`/home/shh/Default-Workspace/nomad-jobs/scripts/fetch-daily.sh`（加锁防重入、写日志 `data/fetch.log`、超过 1 MB 自动轮转、失败保留旧数据）

```bash
# 查看定时器状态与下次运行时间
systemctl --user list-timers nomadjobs-fetch.timer

# 立即手动触发一次（验证用）
systemctl --user start nomadjobs-fetch.service
journalctl --user -u nomadjobs-fetch.service -n 30

# 暂停 / 恢复
systemctl --user disable --now nomadjobs-fetch.timer
systemctl --user enable --now nomadjobs-fetch.timer
```

如果以后装好了 cronie（`sudo pacman -S cronie && sudo systemctl enable --now cronie`），脚本也已兼容 crontab，直接加这一行即可（可与 systemd 定时器二选一）：

```cron
0 8,20 * * * /home/shh/Default-Workspace/nomad-jobs/scripts/fetch-daily.sh
```

### 2. GitHub Actions 定时抓取并发布（已配置）

- 工作流：`.github/workflows/pages.yml`
- 触发：推送到 `main`、每天 00:00 / 12:00 UTC（北京时间 08:00 / 20:00）定时、以及手动 `workflow_dispatch`
- 流程：跑离线测试 → `python3 -m nomadjobs fetch` 抓取并生成 `web/data/jobs.json` → 上传并部署到 GitHub Pages；定时运行会写一个 `.github/last-fetch.txt` 心跳提交，避免公开仓库 60 天无活动被自动停用定时任务

说明：
- 电鸭 RSS 只保留最新 25 条，抓取频率越高，能沉淀的社区招聘帖越完整；其余来源每天 1–2 次足够。
- Himalayas 每轮最多抓 10 页（200 条），遇到整页均已入库会提前停止；库内岗位超过 60 天自动不再展示，因此库会稳定在几百条规模。
- GitHub 托管在海外，国内访问可能较慢；如以后需要国内加速，可把同一份 `web/` 再同步到对象存储 + CDN。

## 部署（已上线 GitHub Pages）

站点是纯静态文件，目前通过 **GitHub Pages + Actions** 免费托管并自动更新（见上方「在线访问」）。

- 更新流程：`git push` 或 Actions 定时/手动触发 → 抓取 → 部署；无需本地构建或提交生成文件（`web/data/jobs.json` 已加入 `.gitignore`，在 Actions 中现场生成）。
- 备选托管：Cloudflare Pages / Vercel / 阿里云 OSS + CDN（上传 `web/` 目录即可）；自己的小服务器可运行 `python3 -m nomadjobs serve --host 0.0.0.0 --port 8000`（建议前置 Nginx/Caddy 提供 HTTPS）。

本地维护成本：无数据库服务、无第三方依赖；磁盘占用为 SQLite 数据库（约 1 MB）+ 静态文件（约 350 KB）。

## 目录结构

```
nomad-jobs/
├── README.md
├── .github/workflows/pages.yml # GitHub Actions：定时抓取 + 测试 + 部署到 Pages
├── docs/SOURCES.md            # 各来源 robots / 条款核查与收录说明
├── scripts/fetch-daily.sh     # 定时抓取脚本（供 cron 调用）
├── nomadjobs/
│   ├── __main__.py            # CLI：fetch / build / serve / status
│   ├── config.py              # 路径、UA、限速、抓取量等配置
│   ├── fetchutil.py           # 礼貌 GET：自报身份、同域名限速、超时、限次重试、gzip
│   ├── models.py              # FetchContext / SourceResult
│   ├── normalize.py           # HTML 清洗、中文类别、地区识别、薪资、标签、去重键
│   ├── db.py                  # SQLite 建表、upsert、运行记录
│   ├── pipeline.py            # 抓取流水线 + 导出静态数据集（去重、过期、统计）
│   ├── server.py              # 本地静态服务器
│   └── sources/               # 每个来源一个模块：parse()（纯函数，可测）+ fetch()
│       ├── remotive.py  remoteok.py  himalayas.py
│       ├── workingnomads.py  jobicy.py  eleduck.py
├── tests/                     # 33 个离线测试（夹具在 tests/fixtures/）
├── web/                       # 站点（纯静态）
│   ├── index.html
│   ├── assets/style.css  assets/app.js
│   └── data/jobs.json         # 抓取/构建生成，勿手改
└── data/                      # 运行时生成：jobs.db（SQLite，自动创建）
```

## 增加一个新来源

1. 在 `nomadjobs/sources/` 新建模块，定义 `SOURCE` 元信息（含 `robots_note` 与 `note`）、纯函数 `parse(payload)` 和 `fetch(ctx)`，用 `normalize.build_job(...)` 产出统一结构。
2. 在 `nomadjobs/sources/__init__.py` 的 `MODULES` 中登记。
3. 在 `tests/fixtures/` 放一份小样本，并在 `tests/test_pipeline.py` 加解析测试。
4. 先确认该来源的 robots.txt / 条款允许，不抓需要登录或人机验证的页面，不绕过反爬。

## 运行测试

```bash
cd /home/shh/Default-Workspace/nomad-jobs
python3 -m unittest discover -s tests -v
```

测试完全离线（不访问网络），覆盖：各来源解析、文本/类别/地区/薪资/去重键、入库保留首次发现时间、导出时去重合并与过期过滤、单来源失败隔离、电鸭噪音二次过滤、本地静态服务器响应头。

## 已知限制

- 海外站点为主，中文岗位目前很少（电鸭是唯一中文来源，且 RSS 只给最新 25 条）；「中国」地区筛选结果很少，找面向亚洲/全球的岗位更现实。
- Remotive API 当前只返回 10 条；不抓网页端（robots 不允许）。
- 岗位描述只用于生成卡片摘要，不展示全文，完整信息请点进原站。
- 薪资排序是静态汇率/工时的估算，仅作参考；来源未标薪资的岗位排在最后。
- 电鸭是社区帖子，包含个人接单/合作信息，卡片有「社区帖 · 请自行甄别」提示。
- 分类采用规则匹配，个别跨职能岗位（如 Technical Support、Project Manager）可能归类不完美，可按需调整 `normalize.py` 的规则。
