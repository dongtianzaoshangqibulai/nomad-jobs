"""Remote OK —— 公开 JSON API（https://remoteok.com/api）。

使用条款：必须链接回 Remote OK 上的岗位 URL（follow 链接，不加 nofollow），
并注明 Remote OK 为来源。本站卡片外链为普通 follow 链接，并显示 Remote OK 来源标识。
"""

from __future__ import annotations

import json

from ..fetchutil import FetchError, polite_get
from ..models import FetchContext, SourceResult
from ..normalize import (
    build_job,
    estimate_salary_rank,
    format_salary,
    from_unix,
    parse_iso,
)

SOURCE = {
    "id": "remoteok",
    "name": "Remote OK",
    "homepage": "https://remoteok.com",
    "note": "公开 JSON API；按条款以可跟随链接回原站并注明来源",
    "robots_note": "robots.txt 允许访问；API 条款要求回链（follow）并署名。",
    "available": True,
}

API_URL = "https://remoteok.com/api"


def parse(payload: list) -> list[dict]:
    jobs: list[dict] = []
    if not isinstance(payload, list):
        return jobs
    for it in payload:
        if not isinstance(it, dict):
            continue
        # 第一条是条款说明（含 legal 字段），没有岗位 id
        if it.get("legal") or not it.get("id") or not it.get("position"):
            continue
        url = it.get("url") or it.get("apply_url") or ""
        if not url:
            continue
        smin, smax = it.get("salary_min") or 0, it.get("salary_max") or 0
        salary = format_salary(
            smin if smin and smin > 0 else None,
            smax if smax and smax > 0 else None,
            "USD",
            "annual",
        )
        salary_rank = estimate_salary_rank(smin or None, smax or None, "USD", "annual") if salary else 0
        published = parse_iso(it.get("date")) or from_unix(it.get("epoch"))
        try:
            jobs.append(
                build_job(
                    source="remoteok",
                    source_id=str(it.get("id")),
                    title=it.get("position") or "",
                    company=it.get("company") or "",
                    location=it.get("location") or "",
                    salary=salary,
                    salary_rank=salary_rank,
                    tags=it.get("tags") or [],
                    tag_first=True,
                    url=url,
                    apply_url=it.get("apply_url") or url,
                    published_at=published,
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
    return SourceResult(jobs, f"API 返回 {len(jobs)} 条")
