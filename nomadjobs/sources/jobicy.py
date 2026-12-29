"""Jobicy —— 公开远程岗位 API v2（https://jobicy.com/api/v2/remote-jobs）。

官方提示：需清晰署名 Jobicy 并提供指向来源的直达链接，申请按钮跳回原站岗位 URL。
"""

from __future__ import annotations

import ast
import json

from ..config import JOBICY_COUNT_DEFAULT
from ..fetchutil import FetchError, polite_get
from ..models import FetchContext, SourceResult
from ..normalize import (
    build_job,
    estimate_salary_rank,
    format_salary,
    parse_iso,
)

SOURCE = {
    "id": "jobicy",
    "name": "Jobicy",
    "homepage": "https://jobicy.com",
    "note": "公开远程岗位 API；按官方要求署名并跳转原站",
    "robots_note": "官方公开 API；不抓取网页。",
    "available": True,
}

API_URL = "https://jobicy.com/api/v2/remote-jobs?count={count}"


def _as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x) for x in value if x]
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return []
        try:
            parsed = ast.literal_eval(s)
            if isinstance(parsed, (list, tuple)):
                return [str(x) for x in parsed if x]
        except (ValueError, SyntaxError):
            pass
        return [s]
    return [str(value)]


def parse(payload: dict) -> list[dict]:
    jobs: list[dict] = []
    for it in payload.get("jobs") or []:
        if not isinstance(it, dict):
            continue
        url = (it.get("url") or "").strip()
        title = it.get("jobTitle") or ""
        if not url or not title:
            continue
        industries = _as_list(it.get("jobIndustry"))
        min_s, max_s = it.get("salaryMin"), it.get("salaryMax")
        currency, period = it.get("salaryCurrency"), it.get("salaryPeriod")
        salary = format_salary(min_s, max_s, currency, period)
        salary_rank = estimate_salary_rank(min_s, max_s, currency, period) if salary else 0
        tags = [i.lower() for i in industries]
        try:
            jobs.append(
                build_job(
                    source="jobicy",
                    source_id=str(it.get("id") or url),
                    title=title,
                    company=it.get("companyName") or "",
                    location=it.get("jobGeo") or "",
                    salary=salary,
                    salary_rank=salary_rank,
                    category_hints=industries,
                    tags=tags,
                    url=url,
                    apply_url=url,
                    published_at=parse_iso(it.get("pubDate")),
                    expires_at=parse_iso(it.get("expiryDate")),
                    description=it.get("jobDescription") or it.get("jobExcerpt") or "",
                    origin="direct",
                )
            )
        except Exception:
            continue
    return jobs


def fetch(ctx: FetchContext) -> SourceResult:
    count = int(ctx.options.get("jobicy_count") or JOBICY_COUNT_DEFAULT)
    raw = polite_get(API_URL.format(count=count))
    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise FetchError(f"响应不是合法 JSON：{exc}") from exc
    jobs = parse(payload)
    return SourceResult(jobs, f"API 返回 {len(jobs)} 条（请求 count={count}）")
