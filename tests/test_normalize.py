"""字段归一化单元测试：文本、地区、类别、薪资、标签、去重键。"""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nomadjobs import normalize as N  # noqa: E402
from nomadjobs.sources.eleduck import is_relevant  # noqa: E402


class TextTests(unittest.TestCase):
    def test_strip_html_removes_tags_and_scripts(self):
        raw = "<div><p>Hello <b>world</b> &amp; friends</p><script>alert(1)</script><style>.x{}</style></div>"
        self.assertEqual(N.strip_html(raw), "Hello world & friends")

    def test_clean_text_preserves_chinese_punctuation(self):
        s = N.clean_text("  远程全职，\n可在家办公：待遇优厚！  ")
        self.assertEqual(s, "远程全职， 可在家办公：待遇优厚！")

    def test_unescape_text(self):
        self.assertEqual(N.unescape_text("van den Boom &#038; Assoc"), "van den Boom & Assoc")

    def test_make_snippet_short_and_long(self):
        self.assertEqual(N.make_snippet("短文本"), "短文本")
        long_text = "第一句话。第二句话。第三句话。" * 10
        snip = N.make_snippet(long_text, limit=30)
        self.assertLessEqual(len(snip), 32)
        self.assertTrue(snip.endswith("…"))
        self.assertFalse(snip.startswith(" "))


class RegionTests(unittest.TestCase):
    def test_common_locations(self):
        cases = {
            "USA": ["北美"],
            "US Only": ["北美"],
            "Worldwide": ["全球"],
            "Anywhere": ["全球"],
            "Remote": ["全球"],
            "Europe": ["欧洲"],
            "Asia": ["亚洲"],
            "APAC": ["亚洲"],
            "Poland": ["欧洲"],
            "Brazil": ["拉美"],
            "Australia": ["大洋洲"],
            "Liberia": ["中东与非洲"],
            "Memphis": ["北美"],
            "Calgary": ["北美"],
            "Time zone: CET (+/- 3 hours)": ["欧洲"],
            "China": ["亚洲", "中国"],
            "中国上海": ["亚洲", "中国"],
            "Hong Kong": ["亚洲"],
            "": ["未注明"],
            "Mars Colony": ["其他"],
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(N.detect_regions(raw), expected)

    def test_multi_region_location(self):
        raw = "Europe, Latin America, APAC, Middle East, USA, Canada, Morocco, South Africa"
        regions = N.detect_regions(raw)
        for r in ["亚洲", "欧洲", "北美", "拉美", "中东与非洲"]:
            self.assertIn(r, regions)
        self.assertNotIn("大洋洲", regions)

    def test_united_states_not_confused_with_latin_america(self):
        self.assertEqual(
            N.detect_regions("Anywhere in PT, MT, CT, ET in the United States"),
            ["北美"],
        )
        regions = N.detect_regions("the US, Canada, Mexico, the EU, the UK, Norway, Switzerland, Iceland, and Monaco")
        self.assertIn("北美", regions)
        self.assertIn("欧洲", regions)
        self.assertIn("拉美", regions)

    def test_long_country_list_compressed(self):
        job = N.build_job(
            source="himalayas", source_id="x", title="Engineer", company="Acme",
            location=", ".join(["Germany", "France", "Spain", "Italy", "Poland", "Austria", "Belgium", "Sweden"]),
            location_count=8, url="https://example.com/job/1",
            published_at=datetime(2026, 12, 20, tzinfo=timezone.utc),
        )
        self.assertIn("8 个国家/地区", job["location"])
        self.assertEqual(job["regions"], ["欧洲"])


class CategoryTests(unittest.TestCase):
    def test_hints_priority(self):
        self.assertEqual(N.infer_category(["Software Development"], "Tech Lead Full-Stack Rails Engineer"), "技术研发")
        self.assertEqual(N.infer_category(["Sales"], "Regional Vice President of Sales - US"), "销售与商务")
        self.assertEqual(N.infer_category(["Customer Service"], "Customer Service Representative"), "客户支持")
        self.assertEqual(N.infer_category(["Finance"], "Payments Operations Specialist"), "财务与法务")
        self.assertEqual(N.infer_category(["Human Resources"], "Director, HR Business Partnerships"), "人力资源")
        self.assertEqual(N.infer_category(["Developer"], "Senior Software Engineer"), "技术研发")
        self.assertEqual(N.infer_category(["Marketing & Sales"], "Growth Lead"), "市场与增长")
        self.assertEqual(N.infer_category(["Writing"], "Content Writer"), "内容与写作")
        self.assertEqual(N.infer_category(["Education"], "Math Tutor"), "教育")
        self.assertEqual(N.infer_category(["Healthcare"], "Registered Nurse"), "医疗健康")
        self.assertEqual(N.infer_category(["Operations"], "Operations Coordinator"), "运营")

    def test_title_fallback_and_tag_first(self):
        self.assertEqual(N.infer_category([], "Content Orchestrator", ["design", "marketing"]), "内容与写作")
        self.assertEqual(
            N.infer_category([], "Senior DevOps Engineer", ["devops", "programming"], tag_first=True),
            "技术研发",
        )
        self.assertEqual(N.infer_category([], "Sales Engineer", []), "销售与商务")
        self.assertEqual(N.infer_category([], "Technical Project Manager", []), "产品与项目")
        self.assertEqual(N.infer_category(["Other"], "Warehouse Helper"), "其他")
        self.assertEqual(N.infer_category(["Other"], "Technical Support Specialist"), "客户支持")

    def test_build_job_category_override_and_unknown(self):
        job = N.build_job(
            source="eleduck", source_id="abc", title="远程全职-AI开发招聘", company="电鸭社区",
            location="远程（不限地区）", category_override="社区招聘 / 接单",
            url="https://eleduck.com/posts/abc", published_at=datetime(2026, 12, 29, tzinfo=timezone.utc),
            origin="community",
        )
        self.assertEqual(job["category"], "社区招聘 / 接单")
        self.assertEqual(job["regions"], ["全球"])
        self.assertEqual(job["origin"], "community")


class SalaryTests(unittest.TestCase):
    def test_format_salary(self):
        self.assertEqual(N.format_salary("112000", "161000", "USD", "annual"), "$112,000 – $161,000 / 年")
        self.assertEqual(N.format_salary(23, 32, "USD", "hourly"), "$23 – $32 / 小时")
        self.assertEqual(N.format_salary(None, 5000, "EUR", "monthly"), "€5,000 / 月")
        self.assertEqual(N.format_salary(0, 0, "USD", "annual"), "")
        self.assertEqual(N.format_salary(None, None, "USD", "annual"), "")
        self.assertEqual(N.format_salary("120000", "120000", "PLN", "yearly"), "zł120,000 / 年")
        self.assertEqual(N.format_salary("100", "125.5", "GBP", "daily"), "£100 – £125.5 / 天")

    def test_salary_rank(self):
        self.assertEqual(N.estimate_salary_rank(100000, 150000, "USD", "annual"), 150000)
        self.assertEqual(N.estimate_salary_rank(23, 32, "USD", "hourly"), 32 * 2080)
        self.assertGreater(N.estimate_salary_rank(100000, None, "EUR", "annual"), 100000)
        self.assertEqual(N.estimate_salary_rank_from_text("$75k - $95k"), 95000)
        self.assertEqual(N.estimate_salary_rank_from_text("$14 - $20/hour"), 20 * 2080)
        self.assertEqual(N.estimate_salary_rank_from_text("$35,3k- $52k"), 52000)
        self.assertEqual(N.estimate_salary_rank_from_text(""), 0.0)

    def test_clean_salary(self):
        self.assertEqual(N.clean_salary("  $75k - $95k "), "$75k - $95k")
        self.assertEqual(N.clean_salary("Competitive"), "")
        self.assertEqual(N.clean_salary(None), "")

    def test_extract_salary_from_post(self):
        self.assertEqual(
            N.extract_salary_from_post("【线上兼职】韩国ZIBA招募小红书图文创作者｜参考稿费70元/篇｜无需到店"),
            "稿费70元/篇",
        )
        self.assertEqual(N.extract_salary_from_post("普通帖子没有薪资信息"), "")
        self.assertIn("25k-35k", N.extract_salary_from_post("AI开发工程师，月薪 25k-35k，可远程。"))


class TagAndDedupTests(unittest.TestCase):
    def test_clean_tags(self):
        tags = N.clean_tags(["Python", "python", "Full Time", "Remote", "aws", "  SQL ", "x" * 40, "docker", "go", "rust", "css"])
        self.assertEqual(tags, ["python", "aws", "sql", "docker", "go", "rust"])

    def test_dedup_key_matches_across_sources_and_variants(self):
        k1 = N.dedup_key("Senior Software Engineer (Remote)", "Acme, Inc.")
        k2 = N.dedup_key("Senior Software Engineer", "Acme")
        k3 = N.dedup_key("Senior Software Engineer - Fully Remote", "Acme LLC")
        self.assertTrue(k1)
        self.assertEqual(k1, k2)
        self.assertEqual(k1, k3)

    def test_dedup_key_keeps_distinct_qualifiers(self):
        base = N.dedup_key("Senior Software Engineer, Backend (Mexico)", "Sezzle")
        self.assertNotEqual(base, N.dedup_key("Senior Software Engineer, Backend (Colombia)", "Sezzle"))
        self.assertNotEqual(
            N.dedup_key("Senior DevOps Engineer (GCP)", "Proxify"),
            N.dedup_key("Senior DevOps Engineer (Azure)", "Proxify"),
        )
        self.assertNotEqual(
            N.dedup_key("Senior Software Engineer, Backend (International Payments)", "Affirm"),
            N.dedup_key("Senior Software Engineer, Backend (Fraud)", "Affirm"),
        )

    def test_dedup_key_empty_company(self):
        self.assertEqual(N.dedup_key("Engineer", ""), "")
        self.assertEqual(N.dedup_key("", "Acme"), "")


class DateAndValidationTests(unittest.TestCase):
    def test_parse_dates(self):
        self.assertEqual(N.to_iso_utc(N.parse_iso("2026-12-17T08:53:56")), "2026-12-17T08:53:56+00:00")
        self.assertEqual(N.to_iso_utc(N.parse_iso("2026-12-17T08:53:56Z")), "2026-12-17T08:53:56+00:00")
        self.assertEqual(N.to_iso_utc(N.parse_iso("2026-12-17T10:53:56+02:00")), "2026-12-17T08:53:56+00:00")
        self.assertEqual(N.to_iso_utc(N.from_unix(1798519732)), "2026-12-29T04:48:52+00:00")
        self.assertEqual(
            N.to_iso_utc(N.parse_rfc822("Tue, 29 Dec 2026 06:22:09 GMT")),
            "2026-12-29T06:22:09+00:00",
        )
        self.assertIsNone(N.parse_iso("not a date"))
        self.assertIsNone(N.from_unix(-1))

    def test_valid_url(self):
        self.assertTrue(N.is_valid_url("https://example.com/job"))
        self.assertFalse(N.is_valid_url("javascript:alert(1)"))
        self.assertFalse(N.is_valid_url(""))

    def test_eleduck_relevance_filter(self):
        self.assertTrue(is_relevant("远程全职-AI开发招聘", "AI开发工程师，月薪 25k-35k"))
        self.assertTrue(is_relevant("【线上兼职】招募小红书图文创作者", "寻找有合作意向的创作者"))
        self.assertFalse(is_relevant("稳定项目寻求线上合伙人", "寻找靠谱副业伙伴"))
        self.assertFalse(is_relevant("腾龙负责人", "腾龙公司直属公司开户，招聘专员"))
        self.assertFalse(is_relevant("有人招助理或者学徒之类的吗", "我想学习"))
        self.assertFalse(is_relevant("异地生活后，我对远程协作的看法变了", "远程就是不在办公室"))
        self.assertFalse(is_relevant("做了一个用中文查海外远程岗位的网站", "求提提意见"))


if __name__ == "__main__":
    unittest.main()
