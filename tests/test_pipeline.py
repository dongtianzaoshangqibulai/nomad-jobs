"""来源解析、入库去重、导出数据集与本地服务器的集成测试（全部离线，使用夹具）。"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nomadjobs import db  # noqa: E402
from nomadjobs import normalize as N  # noqa: E402
from nomadjobs.fetchutil import FetchError  # noqa: E402
from nomadjobs.models import FetchContext, SourceResult  # noqa: E402
from nomadjobs.pipeline import build_dataset, build_from_db, run_fetch  # noqa: E402
from nomadjobs.server import make_server  # noqa: E402
from nomadjobs.sources import eleduck, himalayas, jobicy, remoteok, remotive, workingnomads  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
NOW = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)


def _load(name: str):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


class SourceParserTests(unittest.TestCase):
    def test_remotive(self):
        jobs = remotive.parse(_load("remotive.json"))
        self.assertEqual(len(jobs), 2)
        j = jobs[0]
        self.assertEqual(j["source"], "remotive")
        self.assertEqual(j["uid"], f"remotive:{j['source_id']}")
        self.assertTrue(j["title"] and j["url"].startswith("https://remotive.com/"))
        self.assertTrue(j["salary"])
        self.assertEqual(j["regions"], ["北美"])
        self.assertGreater(j["salary_rank"], 0)
        self.assertTrue(j["snippet"])
        self.assertLessEqual(len(j["description"]), N.DESCRIPTION_MAX_CHARS + 1)

    def test_remoteok_skips_legal_item(self):
        jobs = remoteok.parse(_load("remoteok.json"))
        self.assertEqual(len(jobs), 3)
        self.assertTrue(all(j["uid"].startswith("remoteok:") for j in jobs))
        self.assertTrue(all(j["url"].startswith("https://remoteOK.com/") for j in jobs))
        self.assertTrue(all("legal" not in j for j in jobs))

    def test_himalayas(self):
        jobs = himalayas.parse(_load("himalayas.json"))
        self.assertEqual(len(jobs), 2)
        for j in jobs:
            self.assertTrue(j["url"].startswith("https://himalayas.app/"))
            self.assertTrue(j["apply_url"])
            self.assertTrue(j["published_at"].endswith("+00:00"))
        # 多国列表压缩展示
        multi = [j for j in jobs if "个国家/地区" in j["location"]]
        self.assertTrue(multi)

    def test_workingnomads(self):
        jobs = workingnomads.parse(_load("workingnomads.json"))
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["source_id"], "2115893")
        self.assertIn("亚洲", jobs[0]["regions"])

    def test_jobicy(self):
        jobs = jobicy.parse(_load("jobicy.json"))
        self.assertEqual(len(jobs), 3)
        for j in jobs:
            self.assertTrue(j["url"].startswith("https://jobicy.com/jobs/"))
        self.assertTrue(any(j["salary"] for j in jobs))

    def test_eleduck_filters_and_keeps_salary(self):
        jobs, skipped = eleduck.parse((FIX / "eleduck.xml").read_bytes())
        titles = [j["title"] for j in jobs]
        self.assertEqual(len(jobs), 2)
        self.assertEqual(skipped, 6)
        self.assertTrue(any("AI开发招聘" in t for t in titles))
        self.assertTrue(any("小红书图文创作者" in t for t in titles))
        for j in jobs:
            self.assertEqual(j["origin"], "community")
            self.assertEqual(j["category"], "社区招聘 / 接单")
            self.assertEqual(j["regions"], ["全球"])
            self.assertTrue(j["url"].startswith("https://eleduck.com/posts/"))
            self.assertEqual(j["published_at"], "2026-12-29T06:22:09+00:00" if "AI开发" in j["title"] else "2026-12-29T06:54:22+00:00")
        kj = next(j for j in jobs if "小红书" in j["title"])
        self.assertEqual(kj["salary"], "稿费70元/篇")


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmpdir = Path(self.tmp.name)
        self.db_path = self.tmpdir / "jobs.db"
        self.out_path = self.tmpdir / "web" / "data" / "jobs.json"

    def tearDown(self):
        self.tmp.cleanup()

    def _fixture_jobs(self):
        jobs = []
        jobs += remotive.parse(_load("remotive.json"))
        jobs += remoteok.parse(_load("remoteok.json"))
        jobs += himalayas.parse(_load("himalayas.json"))
        jobs += workingnomads.parse(_load("workingnomads.json"))
        jobs += jobicy.parse(_load("jobicy.json"))
        jobs += eleduck.parse((FIX / "eleduck.xml").read_bytes())[0]
        return jobs

    def test_upsert_preserves_first_seen(self):
        conn = db.connect(self.db_path)
        try:
            jobs = remotive.parse(_load("remotive.json"))
            j = jobs[0]
            t1 = datetime(2026, 12, 28, 8, 0, tzinfo=timezone.utc)
            t2 = datetime(2026, 12, 29, 8, 0, tzinfo=timezone.utc)
            self.assertEqual(db.upsert_jobs(conn, [j], now=t1), (1, 0))
            j2 = dict(j)
            j2["title"] = j["title"] + "（更新）"
            self.assertEqual(db.upsert_jobs(conn, [j2], now=t2), (0, 1))
            row = conn.execute("SELECT * FROM jobs WHERE uid = ?", (j["uid"],)).fetchone()
            self.assertEqual(row["title"], j["title"] + "（更新）")
            self.assertEqual(row["first_seen_at"], "2026-12-28T08:00:00+00:00")
            self.assertEqual(row["last_seen_at"], "2026-12-29T08:00:00+00:00")
            self.assertEqual(json.loads(row["tags"]), j["tags"])
            self.assertEqual(json.loads(row["regions"]), j["regions"])
        finally:
            conn.close()

    def test_build_dataset_dedup_expiry_and_sorting(self):
        jobs = self._fixture_jobs()
        base = len(jobs)

        # 1) 跨来源重复：换一个来源与公司后缀/标题修饰词，但去重键应一致
        src = next(j for j in jobs if j["source"] == "remotive")
        dupe = dict(src)
        dupe["uid"] = "jobicy:dupe-1"
        dupe["source"] = "jobicy"
        dupe["source_id"] = "dupe-1"
        dupe["title"] = src["title"] + " (Remote)"
        dupe["company"] = src["company"] + " Inc."
        dupe["url"] = "https://jobicy.com/jobs/999999-remote"
        self.assertEqual(dupe["dedup_key"], src["dedup_key"])

        # 2) 超过 60 天的旧岗位
        old = N.build_job(
            source="remotive", source_id="old-1", title="Old Job", company="OldCo",
            url="https://remotive.com/old", published_at=NOW - timedelta(days=90),
        )
        # 3) 已过期的岗位（expires_at 已过）
        expired = N.build_job(
            source="jobicy", source_id="exp-1", title="Expired Job", company="ExpCo",
            url="https://jobicy.com/exp", published_at=NOW - timedelta(days=1),
            expires_at=NOW - timedelta(hours=1),
        )

        conn = db.connect(self.db_path)
        try:
            inserted, _ = db.upsert_jobs(conn, jobs + [dupe, old, expired], now=NOW)
            self.assertEqual(inserted, base + 3)

            ds = build_dataset(conn, self.out_path, now=NOW)
            # 夹具本身已含 1 条跨来源重复（remotive/workingnomads 的 YNAB 岗位），再加手工构造的 1 条
            self.assertEqual(ds["stats"]["total"], base - 1)
            self.assertEqual(ds["stats"]["candidates"], base + 1)
            self.assertEqual(ds["stats"]["duplicates_merged"], 2)

            pubs = [j["published_at"] for j in ds["jobs"]]
            self.assertEqual(pubs, sorted(pubs, reverse=True))
            uids = [f"{j['source']}:{j['source_id']}" for j in ds["jobs"]]
            self.assertNotIn("remotive:old-1", uids)
            self.assertNotIn("jobicy:exp-1", uids)
            self.assertNotIn("jobicy:dupe-1", uids)

            primary = next(j for j in ds["jobs"] if j["title"] == src["title"] and j["company"] == src["company"])
            self.assertEqual(primary["source"], "remotive")
            self.assertEqual({a["source"] for a in primary["also_on"]}, {"workingnomads", "jobicy"})
            self.assertIn(dupe["url"], [a["url"] for a in primary["also_on"]])

            # 字段齐全、内部字段不外泄
            for j in ds["jobs"]:
                for key in ("source", "source_name", "title", "company", "location", "regions",
                            "salary", "has_salary", "category", "tags", "url", "apply_url",
                            "published_at", "snippet", "also_on"):
                    self.assertIn(key, j)
                self.assertNotIn("uid", j)
                self.assertNotIn("dedup_key", j)
                self.assertNotIn("description", j)
                self.assertTrue(N.is_valid_url(j["url"]))

            # 筛选器统计
            cat_names = {c["name"] for c in ds["categories"]}
            self.assertIn("技术研发", cat_names)
            self.assertIn("社区招聘 / 接单", cat_names)
            self.assertIn("全球", {r["name"] for r in ds["regions"]})

            # 来源状态与未收录说明
            self.assertEqual(len([s for s in ds["sources"] if s["available"]]), 6)
            self.assertEqual(ds["excluded_sources"][0]["id"], "weworkremotely")

            # 文件落盘
            self.assertTrue(self.out_path.exists())
            on_disk = json.loads(self.out_path.read_text(encoding="utf-8"))
            self.assertEqual(on_disk["stats"]["total"], base - 1)
            self.assertEqual(len(on_disk["jobs"]), base - 1)
        finally:
            conn.close()

    def test_eleduck_noise_filtered_on_export(self):
        """历史入库的噪音社区帖在导出时会被二次过滤掉。"""
        conn = db.connect(self.db_path)
        try:
            noise = N.build_job(
                source="eleduck", source_id="noise1", title="稳定项目寻求线上合伙人", company="电鸭社区",
                location="远程（不限地区）", category_override="社区招聘 / 接单",
                url="https://eleduck.com/posts/noise1", published_at=NOW - timedelta(hours=2),
                description="寻找靠谱副业伙伴", origin="community",
            )
            good = N.build_job(
                source="eleduck", source_id="good1", title="远程全职-AI开发招聘", company="电鸭社区",
                location="远程（不限地区）", category_override="社区招聘 / 接单",
                url="https://eleduck.com/posts/good1", published_at=NOW - timedelta(hours=1),
                description="AI开发工程师，月薪 25k-35k", origin="community",
            )
            db.upsert_jobs(conn, [noise, good], now=NOW)
            ds = build_dataset(conn, self.out_path, now=NOW)
            titles = [j["title"] for j in ds["jobs"]]
            self.assertEqual(titles, ["远程全职-AI开发招聘"])
        finally:
            conn.close()

    def test_run_fetch_isolates_source_failure(self):
        good = SimpleNamespace(
            SOURCE={"id": "remotive", "name": "Remotive", "homepage": "https://remotive.com",
                    "note": "", "robots_note": "", "available": True},
            fetch=lambda ctx: SourceResult(remotive.parse(_load("remotive.json")), "fixture"),
        )

        def boom(ctx):
            raise FetchError("HTTP 403 Forbidden")

        bad = SimpleNamespace(
            SOURCE={"id": "remoteok", "name": "Remote OK", "homepage": "https://remoteok.com",
                    "note": "", "robots_note": "", "available": True},
            fetch=boom,
        )
        lines: list[str] = []
        results = run_fetch(self.db_path, modules=[good, bad], log=lines.append)
        self.assertEqual([r["ok"] for r in results], [True, False])
        self.assertEqual(results[0]["inserted"], 2)
        self.assertIn("HTTP 403", results[1]["note"])

        # 第二轮只遇到旧数据 → Himalayas 风格的 existing 正常传入
        seen_ctx = {}
        def check_ctx(ctx):
            seen_ctx["existing"] = set(ctx.existing)
            return SourceResult([], "ok")
        good2 = SimpleNamespace(SOURCE=good.SOURCE, fetch=check_ctx)
        run_fetch(self.db_path, modules=[good2], log=lambda *a: None)
        self.assertEqual(len(seen_ctx["existing"]), 2)

        ds = build_from_db(self.db_path, self.out_path, log=lambda *a: None)
        self.assertEqual(ds["stats"]["total"], 2)
        self.assertTrue(self.out_path.exists())
        conn = db.connect(self.db_path)
        try:
            runs = db.latest_runs(conn)
            self.assertFalse(bool(runs["remoteok"]["ok"]))
            self.assertIn("HTTP 403", runs["remoteok"]["note"])
            self.assertTrue(bool(runs["remotive"]["ok"]))
        finally:
            conn.close()


class ServerTests(unittest.TestCase):
    def test_static_server_serves_and_disables_cache(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "index.html").write_text("<h1>游民岗</h1>", encoding="utf-8")
            srv = make_server(port=0, directory=td, quiet=True)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    body = resp.read().decode("utf-8")
                    self.assertIn("游民岗", body)
                    self.assertIn("no-store", resp.headers.get("Cache-Control", ""))
                    self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
