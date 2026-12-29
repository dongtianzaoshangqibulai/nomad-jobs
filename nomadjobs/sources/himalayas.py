"""Himalayas —— 公开岗位 API（https://himalayas.app/jobs/api）。

robots.txt 明确允许 /jobs/api/；接口每页 20 条，使用 nextCursor 游标翻页。
数据量很大（十几万条），默认每轮只抓最近若干页；遇到整页都已入库即提前停止。
"""

from __future__ import annotations

import json
from urllib.parse import quote

from ..config import HIMALAYAS_PAGES_DEFAULT
from ..fetchutil import FetchError, polite_get
from ..models import FetchContext, SourceResult
from ..normalize import (
    build_job,
    estimate_salary_rank,
    format_salary,
    from_unix,
)

SOURCE = {
    "id": "himalayas",
    "name": "Himalayas",
    "homepage": "https://himalayas.app",
    "note": "公开岗位 API（游标分页，增量抓取最近岗位）",
    "robots_note": "robots.txt 明确允许 /jobs/api/*；投递链接带回原站。",
    "available": True,
}

API_URL = "https://himalayas.app/jobs/api?limit=20"


def parse(payload: dict) -> list[dict]:
    jobs: list[dict] = []
    for it in payload.get("jobs") or []:
        if not isinstance(it, dict):
            continue
        url = (it.get("guid") or it.get("applicationLink") or "").strip()
        title = it.get("title") or ""
        if not url or not title:
            continue
        locs = [str(x) for x in (it.get("locationRestrictions") or []) if x]
        location = ", ".join(locs)
        parents = [str(x) for x in (it.get("parentCategories") or []) if x]
        cats = [str(x).replace("-", " ") for x in (it.get("categories") or []) if x]
        hints = parents if parents else cats
        min_s, max_s = it.get("minSalary"), it.get("maxSalary")
        currency, period = it.get("currency"), it.get("salaryPeriod")
        salary = format_salary(min_s, max_s, currency, period)
        salary_rank = estimate_salary_rank(min_s, max_s, currency, period) if salary else 0
        tags = []  # 该接口的分类多为长职位名，不适合当技能标签展示
        try:
            jobs.append(
                build_job(
                    source="himalayas",
                    source_id=url,
                    title=title,
                    company=it.get("companyName") or "",
                    location=location,
                    location_count=len(locs),
                    salary=salary,
                    salary_rank=salary_rank,
                    category_hints=hints,
                    tags=tags,
                    url=url,
                    apply_url=it.get("applicationLink") or url,
                    published_at=from_unix(it.get("pubDate")),
                    expires_at=from_unix(it.get("expiryDate")),
                    description=it.get("description") or it.get("excerpt") or "",
                    origin="direct",
                )
            )
        except Exception:
            continue
    return jobs


def fetch(ctx: FetchContext) -> SourceResult:
    max_pages = int(ctx.options.get("himalayas_pages") or HIMALAYAS_PAGES_DEFAULT)
    cursor: str | None = None
    all_jobs: list[dict] = []
    seen: set[str] = set()
    pages_fetched = 0
    stopped_early = False

    for _ in range(max_pages):
        url = API_URL + (f"&cursor={quote(cursor, safe='')}" if cursor else "")
        raw = polite_get(url)
        try:
            payload = json.loads(raw.decode("utf-8", "replace"))
        except json.JSONDecodeError as exc:
            raise FetchError(f"响应不是合法 JSON：{exc}") from exc
        page_jobs = parse(payload)
        pages_fetched += 1
        if not page_jobs:
            break
        new_on_page = 0
        for j in page_jobs:
            if j["uid"] not in seen:
                seen.add(j["uid"])
                all_jobs.append(j)
            if j["uid"] not in ctx.existing:
                new_on_page += 1
        cursor = payload.get("nextCursor")
        if not cursor:
            break
        # 已有历史数据且整页都是旧岗位 → 说明没有更新的岗位，提前停止以节省请求
        if ctx.existing and new_on_page == 0:
            stopped_early = True
            break

    note = f"抓取 {pages_fetched} 页 / {len(all_jobs)} 条"
    if stopped_early:
        note += "（整页均无新岗位，提前停止）"
    return SourceResult(all_jobs, note)
