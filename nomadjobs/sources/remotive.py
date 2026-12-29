"""Remotive —— 公开岗位 API（https://remotive.com/api/remote-jobs）。

使用条款：官方 API 允许开发者转发岗位，但要求注明 Remotive 为来源，并链接回
Remotive 上的原岗位页面。API 返回的岗位本身已延迟 24 小时以把流量导向 Remotive。
robots.txt 对 /api/* 的 Disallow 面向网页爬虫；本站只调用官方公开 API，不抓取网页。
"""

from __future__ import annotations

import json

from ..fetchutil import FetchError, polite_get
from ..models import FetchContext, SourceResult
from ..normalize import (
    build_job,
    clean_salary,
    estimate_salary_rank_from_text,
    parse_iso,
)

SOURCE = {
    "id": "remotive",
    "name": "Remotive",
    "homepage": "https://remotive.com",
    "note": "官方公开 API；按条款注明来源并链接回原站",
    "robots_note": "官方 API 文档明确开放给开发者转发岗位；本站不抓取网页端。",
    "available": True,
}

API_URL = "https://remotive.com/api/remote-jobs"


def parse(payload: dict) -> list[dict]:
    jobs: list[dict] = []
    for it in payload.get("jobs") or []:
        if not isinstance(it, dict):
            continue
        title = it.get("title") or ""
        url = it.get("url") or ""
        if not title or not url:
            continue
        sid = it.get("id") or url
        salary = clean_salary(it.get("salary") or "")
        try:
            jobs.append(
                build_job(
                    source="remotive",
                    source_id=str(sid),
                    title=title,
                    company=it.get("company_name") or "",
                    location=it.get("candidate_required_location") or "",
                    salary=salary,
                    salary_rank=estimate_salary_rank_from_text(salary),
                    category_hints=[it.get("category") or ""],
                    tags=it.get("tags") or [],
                    url=url,
                    apply_url=url,
                    published_at=parse_iso(it.get("publication_date")),
                    description=it.get("description") or "",
                    origin="direct",
                )
            )
        except Exception:
            continue
    return jobs


def fetch(ctx: FetchContext) -> SourceResult:
    raw = polite_get(API_URL)
    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise FetchError(f"响应不是合法 JSON：{exc}") from exc
    jobs = parse(payload)
    total = payload.get("total-job-count", payload.get("job-count", len(jobs)))
    return SourceResult(jobs, f"API 返回 {len(jobs)} 条（接口标注总数 {total}）")
