# 数据来源核查记录

核查日期：2026-12-29（本机实测 robots.txt、API 条款与返回字段）。
原则：只使用公开 API / 官方 RSS；不登录、不绕过人机验证或反爬；按各站要求署名并保留可跟随的回链；单域名请求间隔 ≥ 1 秒，失败仅有限重试。

## 已收录

### 1. Remotive
- 入口：`https://remotive.com/api/remote-jobs`（JSON）
- 返回：`jobs[]`，字段 `id, url, title, company_name, category, tags, job_type, publication_date, candidate_required_location, salary, description`；接口当前返回 10 条（`total-job-count: 10`）。
- robots.txt：对 `*` 有 `Disallow: /api/*` 等（面向网页爬虫）；本站在用其**官方公开 API**，不抓取网页端。
- 条款（响应体 `0-legal-notice`）：API 供开发者转发岗位；要求链接回 Remotive 上的岗位 URL 并注明 Remotive 为来源；不得提交到 Jooble / Neuvoo / Google Jobs / LinkedIn Jobs 等第三方聚合站；API 岗位延迟 24 小时发布。
- 本站做法：来源徽章注明 Remotive；卡片链接为 follow 外链直指 `remotive.com/remote-jobs/...`。

### 2. Remote OK
- 入口：`https://remoteok.com/api`（JSON 数组，首元素为条款说明，其余为岗位）
- 返回：`slug, id, epoch, date, company, position, tags, description, location, salary_min, salary_max, apply_url, url`；当前 100 条。
- robots.txt：`User-agent: * Allow: /`；带 `Content-Signal: search=yes, ai-train=no, use=reference`（本站不用于训练，只做检索展示与跳转）。
- 条款（首元素 `legal`）：“Please link back (with follow, and without nofollow!) to the URL on Remote OK and mention Remote OK as a source”；不得未经许可使用其 Logo（本站只显示文字「Remote OK」徽章，不使用 Logo）。
- 本站做法：外链 `rel="noopener"`（无 `nofollow`），链接为 Remote OK 岗位页。

### 3. Himalayas
- 入口：`https://himalayas.app/jobs/api?limit=20`（游标分页，持续传回 `nextCursor`；`totalCount` 十几万）
- robots.txt：`Allow: /`、`Allow: /jobs/api/*page=`；`Disallow: /apply`。
- 条款/说明：响应内 `comments` 建议使用 cursor 分页；`applicationLink` 自带 `utm_source=api`，用于把流量带回原站。
- 本站做法：每轮最多抓 10 页（200 条，约 10 秒）；整页岗位都已入库时提前停止；`url` 使用 `guid`（岗位页），`apply_url` 使用 `applicationLink`。

### 4. Working Nomads
- 入口：`https://www.workingnomads.com/api/exposed_jobs/`（JSON，当前 34 条）
- 返回：`url, title, description, company_name, category_name, tags, location, pub_date`。
- robots.txt：`User-agent: * / Disallow:`（未限制）。
- 本站做法：岗位链接使用接口给出的 `url`（`/job/go/<id>/` 跳转链接，回到原站）。

### 5. Jobicy
- 入口：`https://jobicy.com/api/v2/remote-jobs?count=50`（公开 API v2，JSON）
- 返回：`id, url, jobTitle, companyName, jobIndustry, jobType, jobGeo, jobDescription, jobExcerpt, pubDate, expiryDate, salaryMin, salaryMax, salaryCurrency, salaryPeriod` 等。
- 条款（响应体 `friendlyNotice`）：需清晰署名 Jobicy，并提供指向来源的直达链接，所有申请按钮跳转到 feed 中的原岗位 URL。
- 本站做法：来源徽章注明 Jobicy，卡片外链为 feed 中的 `url`。

### 6. 电鸭社区
- 入口：`https://eleduck.com/feed/latest.xml`（站点页脚公开的官方 RSS，最新 25 条社区帖）
- robots.txt：仅 `Disallow: /profile/*`。
- 频道页 `/jobs-channel` 与 `/categories/*` 会跳转 `/verification` 人机验证页，**不访问、不绕过**。
- 本站做法：只取 RSS；按标题的招聘/接单/合作强信号筛选，排除广告（开户、返利、分销、副业等）、求助/求职帖与纯经验分享帖；卡片标注「社区帖 · 请自行甄别」，类别归为「社区招聘 / 接单」；导出时会按当前规则再次过滤历史入库帖。

## 评估后暂未收录

### We Work Remotely
- 入口尝试：`https://weworkremotely.com/remote-jobs.rss`、`/robots.txt` 均返回 HTTP 403 Cloudflare 人机验证页（`Just a moment...`）。
- 结论：不绕过人机验证，暂不收录；如后续官方提供开放 API/RSS 且可直接访问，再按同一规则接入。已在站点页脚与说明中公示原因。

## 未使用的方式
- 不抓取任何需要登录、付费或带验证码的页面。
- 不伪造浏览器 UA、不轮换代理、不并发轰炸；UA 自报 `NomadJobsAggregator/1.0`。
- 不把岗位转载到第三方招聘聚合站（遵守 Remotive 条款）；本站只展示摘要并跳转原站。
