"""电鸭社区 —— 官方 RSS 订阅源（https://eleduck.com/feed/latest.xml）。

电鸭的招聘频道页会跳转到人机验证页（/verification），按合规原则不绕过。
这里只使用站点页脚公开提供的 RSS 源（最新 25 条社区帖），并按标题/正文中的
招聘、接单、合作等信号筛选，排除明显广告与闲聊帖；信息请用户自行甄别。
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..fetchutil import polite_get
from ..models import FetchContext, SourceResult
from ..normalize import (
    build_job,
    extract_salary_from_post,
    parse_rfc822,
    strip_html,
)

SOURCE = {
    "id": "eleduck",
    "name": "电鸭社区",
    "homepage": "https://eleduck.com",
    "note": "官方 RSS（社区最新帖）；仅收录招聘 / 接单 / 合作类帖子，请自行甄别",
    "robots_note": "robots.txt 仅限制 /profile/*；未访问需人机验证的频道页。",
    "available": True,
}

FEED_URL = "https://eleduck.com/feed/latest.xml"

# 强招聘 / 接单 / 合作信号（只看标题）
_INCLUDE_RE = re.compile(
    r"招聘|招募|招人|招助理|招学徒|学徒|寻找|寻求|合伙人|兼职|全职|外包|接单|承接|接活|"
    r"接了.{0,8}活|急招|内推|找人|需要.{0,6}(?:开发|设计|工程师|运营|写手|翻译|助理|客服)|"
    r"(?:招|找|寻|求|聘).{0,4}(?:开发|设计|工程师|运营|写手|翻译|助理|客服|文案|剪辑)|"
    r"hiring|freelance|recruit|\bjob\b|contractor|looking for",
    re.I,
)
# 明显垃圾广告、纯经验分享或拉人头类，排除
_EXCLUDE_RE = re.compile(
    r"开户|腾龙|刷单|返利|博彩|彩票|贷款|代写|韭菜|稳赚|日入|加微信|加我微信|USDT|灰产|黑产|"
    r"洗钱|色情|约炮|副业|日结|跑分|充值|提现|导师|带单|分销|拉新|说说|聊聊|踩的坑|复盘|"
    r"请教|求指点|怎么看|怎么样|投简历.{0,4}石沉大海|提提意见|给点建议|求建议|"
    r"有人招|有没有.{0,8}招|求.{0,4}内推|想找.{0,4}工作|求职|找工作|求.{0,4}带|求收留",
    re.I,
)


def is_relevant(title: str, desc_text: str = "") -> bool:
    """标题含招聘/接单信号，且标题与正文不含垃圾广告、求助帖等排除词。"""
    title = title or ""
    if not _INCLUDE_RE.search(title):
        return False
    haystack = f"{title} {desc_text or ''}"
    return _EXCLUDE_RE.search(haystack) is None


def _item_text(item: ET.Element, tag: str) -> str:
    value = item.findtext(tag)
    return (value or "").strip()


def parse(xml_bytes: bytes) -> tuple[list[dict], int]:
    """解析 RSS，返回 (符合条件的岗位列表, 被过滤掉的条数)。"""
    root = ET.fromstring(xml_bytes)
    channel = root.find("channel")
    if channel is None:
        return [], 0
    jobs: list[dict] = []
    skipped = 0
    for item in channel.findall("item"):
        title = _item_text(item, "title")
        link = _item_text(item, "link")
        desc_html = _item_text(item, "description")
        desc_text = strip_html(desc_html)
        pub = _item_text(item, "pubDate")
        if not title or not link or not link.startswith("https://eleduck.com/posts/"):
            skipped += 1
            continue
        if not is_relevant(title, desc_text[:300]):
            skipped += 1
            continue
        sid = link.rstrip("/").rsplit("/", 1)[-1]
        salary = extract_salary_from_post(f"{title} {desc_text[:400]}")
        try:
            jobs.append(
                build_job(
                    source="eleduck",
                    source_id=sid,
                    title=title,
                    company="电鸭社区",
                    location="远程（不限地区）",
                    salary=salary,
                    category_override="社区招聘 / 接单",
                    tags=[],
                    url=link,
                    apply_url=link,
                    published_at=parse_rfc822(pub),
                    description=desc_text,
                    origin="community",
                )
            )
        except Exception:
            skipped += 1
            continue
    return jobs, skipped


def fetch(ctx: FetchContext) -> SourceResult:
    raw = polite_get(FEED_URL)
    jobs, skipped = parse(raw)
    total = len(jobs) + skipped
    return SourceResult(
        jobs,
        f"RSS 共 {total} 条，符合招聘/接单信号 {len(jobs)} 条（过滤 {skipped} 条）",
    )
