"""Working Nomads —— 公开 JSON 接口（https://www.workingnomads.com/api/exposed_jobs/）。"""

from __future__ import annotations

import hashlib
import json
import re

from ..fetchutil import FetchError, polite_get
from ..models import FetchContext, SourceResult
from ..normalize import build_job, parse_iso

SOURCE = {
    "id": "workingnomads",
    "name": "Working Nomads",
    "homepage": "https://www.workingnomads.com",
    "note": "公开 JSON 接口 /api/exposed_jobs/；跳转链接回原站",
    "robots_note": "robots.txt 未限制；接口为公开暴露。",
    "available": True,
}

API_URL = "https://www.workingnomads.com/api/exposed_jobs/"
_ID_RE = re.compile(r"/job/go/(\d+)")
_ID_HASH = re.compile(r"/job/([a-z0-9-]+)")


def parse(payload: list) -> list[dict]:
    jobs: list[dict] = []
    if not isinstance(payload, list):
        return jobs
    for it in payload:
        if not isinstance(it, dict):
            continue
        url = (it.get("url") or "").strip()
        title = it.get("title") or ""
        if not url or not title:
            continue
        m = _ID_RE.search(url) or _ID_HASH.search(url)
        sid = m.group(1) if m else hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
        tags_raw = it.get("tags") or ""
        tags = [t for t in str(tags_raw).split(",") if t.strip()] if isinstance(tags_raw, str) else (tags_raw or [])
        try:
            jobs.append(
                build_job(
                    source="workingnomads",
                    source_id=sid,
                    title=title,
                    company=it.get("company_name") or "",
                    location=it.get("location") or "",
                    category_hints=[it.get("category_name") or ""],
                    tags=tags,
                    url=url,
                    apply_url=url,
                    published_at=parse_iso(it.get("pub_date")),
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
