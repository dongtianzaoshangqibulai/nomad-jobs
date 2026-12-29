"""抓取流水线：依次运行各来源、写库，并生成前端用的静态数据集。"""

from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from . import db
from .config import (
    DATASET_LIMIT,
    DATASET_PATH,
    DB_PATH,
    HIMALAYAS_PAGES_DEFAULT,
    JOBICY_COUNT_DEFAULT,
    MAX_AGE_DAYS,
)
from .models import FetchContext
from .normalize import CATEGORY_ORDER, REGIONS_ORDER, now_utc, to_iso_utc
from .sources import EXCLUDED_SOURCES, MODULES, SOURCE_NAMES, SOURCES
from .sources.eleduck import is_relevant as eleduck_is_relevant

SOURCE_PRIORITY = {s["id"]: i for i, s in enumerate(SOURCES)}


def run_fetch(
    db_path: Path | str | None = None,
    *,
    modules=None,
    only: list[str] | tuple[str, ...] | None = None,
    himalayas_pages: int = HIMALAYAS_PAGES_DEFAULT,
    jobicy_count: int = JOBICY_COUNT_DEFAULT,
    log=print,
) -> list[dict]:
    """依次抓取来源并入库。单个来源失败不影响其他来源。返回每个来源的结果摘要。"""
    conn = db.connect(db_path or DB_PATH)
    mods = list(modules) if modules is not None else list(MODULES)
    if only:
        wanted = set(only)
        mods = [m for m in mods if m.SOURCE["id"] in wanted]

    results: list[dict] = []
    for mod in mods:
        meta = mod.SOURCE
        sid, name = meta["id"], meta["name"]
        started = now_utc()
        existing = db.get_existing_ids(conn, sid)
        ctx = FetchContext(
            existing=existing,
            options={"himalayas_pages": himalayas_pages, "jobicy_count": jobicy_count},
        )
        try:
            res = mod.fetch(ctx)
            inserted, updated = db.upsert_jobs(conn, res.jobs, now=now_utc())
            db.record_run(
                conn, sid, started, now_utc(),
                ok=True, fetched=len(res.jobs), inserted=inserted, updated=updated, note=res.note,
            )
            results.append(
                {"source": sid, "name": name, "ok": True, "fetched": len(res.jobs),
                 "inserted": inserted, "updated": updated, "note": res.note}
            )
            log(f"  ✓ {name}: 获取 {len(res.jobs)} 条（新增 {inserted} / 更新 {updated}）{('— ' + res.note) if res.note else ''}")
        except Exception as exc:  # 单个来源失败不中断整轮
            try:
                conn.rollback()
            except Exception:
                pass
            err = f"{type(exc).__name__}: {exc}"
            db.record_run(conn, sid, started, now_utc(), ok=False, note=err)
            results.append({"source": sid, "name": name, "ok": False, "fetched": 0, "note": err})
            log(f"  ✗ {name}: 抓取失败 — {err}")
    conn.close()
    return results


def _safe_json_list(raw) -> list:
    if isinstance(raw, list):
        return raw
    try:
        val = json.loads(raw or "[]")
        return val if isinstance(val, list) else []
    except (TypeError, ValueError):
        return []


def build_dataset(
    conn,
    out_path: Path | str | None = None,
    *,
    now: datetime | None = None,
    max_age_days: int = MAX_AGE_DAYS,
    limit: int = DATASET_LIMIT,
) -> dict:
    """从数据库生成去重后的静态数据集 JSON，返回数据集字典。"""
    now = now or now_utc()
    cutoff_iso = to_iso_utc(now - timedelta(days=max_age_days))
    now_iso = to_iso_utc(now)
    runs = db.latest_runs(conn)

    cands: list[dict] = []
    for r in db.all_jobs(conn):
        pub = r["published_at"] or ""
        if pub < cutoff_iso:
            continue
        if r["expires_at"] and r["expires_at"] < now_iso:
            continue
        src = r["source"]
        # 电鸭社区帖在导出时按当前规则再筛一次，避免历史入库的噪音帖残留
        if src == "eleduck" and not eleduck_is_relevant(r["title"] or "", (r["description"] or "")[:300]):
            continue
        cands.append(
            {
                "uid": r["uid"],
                "source": src,
                "source_name": SOURCE_NAMES.get(src, src),
                "source_id": r["source_id"],
                "title": r["title"],
                "company": r["company"] or "未注明",
                "location": r["location"] or "未注明",
                "regions": _safe_json_list(r["regions"]) or ["未注明"],
                "salary": r["salary"] or "",
                "has_salary": bool(r["has_salary"]),
                "salary_rank": float(r["salary_rank"] or 0),
                "category": r["category"] or "其他",
                "tags": _safe_json_list(r["tags"]),
                "url": r["url"],
                "apply_url": r["apply_url"] or r["url"],
                "published_at": pub,
                "snippet": r["snippet"] or "",
                "origin": r["origin"] or "direct",
                "dedup_key": r["dedup_key"] or "",
                "also_on": [],
            }
        )

    # 主条目规则：最早发布的优先，其次按来源优先级，再按 uid 保证确定性
    cands.sort(key=lambda c: (c["published_at"], SOURCE_PRIORITY.get(c["source"], 99), c["uid"]))
    primaries: dict[str, dict] = {}
    merged = 0
    for c in cands:
        if c["dedup_key"]:
            key = "d:" + c["dedup_key"]
        else:
            key = "u:" + c["url"].split("?")[0].rstrip("/").lower()
        existing = primaries.get(key)
        if existing is not None:
            if c["source"] != existing["source"]:
                if not any(a["source"] == c["source"] and a["url"] == c["url"] for a in existing["also_on"]):
                    existing["also_on"].append(
                        {"source": c["source"], "source_name": c["source_name"], "url": c["url"]}
                    )
            merged += 1
            continue
        primaries[key] = c

    jobs = sorted(primaries.values(), key=lambda c: c["published_at"], reverse=True)
    if limit and len(jobs) > limit:
        jobs = jobs[:limit]

    # 清理内部字段
    for j in jobs:
        j.pop("dedup_key", None)
        j.pop("uid", None)

    # 各来源状态
    run_info = {}
    for sid, row in runs.items():
        run_info[sid] = {
            "finished_at": row["finished_at"],
            "ok": bool(row["ok"]),
            "fetched": row["fetched"],
            "inserted": row["inserted"],
            "updated": row["updated"],
            "note": row["note"] or "",
        }

    sources_out: list[dict] = []
    for meta in SOURCES:
        sid = meta["id"]
        sources_out.append(
            {
                "id": sid,
                "name": meta["name"],
                "homepage": meta["homepage"],
                "note": meta["note"],
                "robots_note": meta.get("robots_note", ""),
                "available": bool(meta.get("available", True)),
                "count": sum(1 for j in jobs if j["source"] == sid),
                "also_count": sum(1 for j in jobs for a in j["also_on"] if a["source"] == sid),
                "last_run": run_info.get(sid),
            }
        )
    excluded_out = [
        {"id": e["id"], "name": e["name"], "homepage": e["homepage"], "reason": e["reason"]}
        for e in EXCLUDED_SOURCES
    ]

    # 筛选器统计
    cat_counter = Counter(j["category"] for j in jobs)
    categories = [{"name": c, "count": cat_counter.get(c, 0)} for c in CATEGORY_ORDER if cat_counter.get(c, 0) > 0]
    reg_counter = Counter(r for j in jobs for r in j["regions"])
    regions = [{"name": r, "count": reg_counter.get(r, 0)} for r in REGIONS_ORDER if reg_counter.get(r, 0) > 0]
    tag_counter = Counter(t for j in jobs for t in j["tags"])
    top_tags = [{"name": t, "count": n} for t, n in tag_counter.most_common(14)]

    last_ok = None
    for info in run_info.values():
        if info["ok"] and (last_ok is None or (info["finished_at"] or "") > last_ok):
            last_ok = info["finished_at"]

    dataset = {
        "version": 1,
        "generated_at": now_iso,
        "updated_at": last_ok or now_iso,
        "stats": {
            "total": len(jobs),
            "candidates": len(cands),
            "duplicates_merged": merged,
            "by_source": {s["id"]: s["count"] for s in sources_out},
        },
        "categories": categories,
        "regions": regions,
        "top_tags": top_tags,
        "sources": sources_out,
        "excluded_sources": excluded_out,
        "jobs": jobs,
    }

    out = Path(out_path or DATASET_PATH)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(dataset, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, out)
    return dataset


def build_from_db(db_path: Path | str | None = None, out_path: Path | str | None = None, *, log=print) -> dict:
    conn = db.connect(db_path or DB_PATH)
    try:
        ds = build_dataset(conn, out_path)
    finally:
        conn.close()
    log(
        f"  已生成数据集：{ds['stats']['total']} 个岗位（原始 {ds['stats']['candidates']} 条，"
        f"合并重复 {ds['stats']['duplicates_merged']} 条）→ {out_path or DATASET_PATH}"
    )
    return ds
