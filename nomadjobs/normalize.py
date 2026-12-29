"""字段归一化：HTML 清洗、中文类别、地区识别、薪资格式化、标签与去重键。"""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

from .config import DESCRIPTION_MAX_CHARS, SNIPPET_CHARS

# ---------------------------------------------------------------------------
# 时间
# ---------------------------------------------------------------------------

def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def to_iso_utc(dt: datetime | None) -> str:
    """统一转换成 UTC ISO 8601 字符串（秒级），便于字典序排序。"""
    if dt is None:
        dt = now_utc()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_iso(value: str | None) -> datetime | None:
    """解析 ISO 8601 时间（支持 Z 后缀与无时区）。"""
    if not value:
        return None
    s = str(value).strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def from_unix(value) -> datetime | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v <= 0:
        return None
    try:
        return datetime.fromtimestamp(v, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def parse_rfc822(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# 文本清洗
# ---------------------------------------------------------------------------

class _TextExtractor(HTMLParser):
    _SKIP = {"script", "style", "noscript", "svg", "template", "iframe"}
    _BLOCK = {
        "p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
        "tr", "td", "th", "table", "section", "article", "header", "footer",
        "blockquote", "pre", "hr", "dt", "dd",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self._skip_depth += 1
        elif tag in self._BLOCK:
            self.parts.append(" ")

    def handle_startendtag(self, tag, attrs):
        if tag in self._BLOCK:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in self._SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self._BLOCK:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self._skip_depth:
            self.parts.append(data)


def strip_html(raw: str | None) -> str:
    """把 HTML 片段转为可读纯文本。"""
    if not raw:
        return ""
    parser = _TextExtractor()
    try:
        parser.feed(str(raw))
        parser.close()
    except Exception:  # 极端畸形 HTML 兜底
        return clean_text(re.sub(r"<[^>]+>", " ", str(raw)))
    return clean_text("".join(parser.parts))


def clean_text(value: str | None) -> str:
    """压缩空白、去掉零宽字符；保留中文全角标点（不做 NFKC）。"""
    if value is None:
        return ""
    s = unicodedata.normalize("NFC", str(value))
    s = s.replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", s).strip()


def unescape_text(value: str | None) -> str:
    """解码 HTML 实体（如 &#038; → &），用于来源标题/公司名等纯文本字段。"""
    if value is None:
        return ""
    return html.unescape(str(value))


def make_snippet(text: str, limit: int = SNIPPET_CHARS) -> str:
    """截取摘要：尽量在句末或词边界处截断。"""
    t = clean_text(text)
    if len(t) <= limit:
        return t
    cut = t[:limit]
    # 优先在句末标点处截断
    for sep in ("。", "！", "？", ". ", "! ", "? ", "；", "; "):
        idx = cut.rfind(sep)
        if idx >= limit * 0.55:
            return cut[: idx + len(sep)].strip() + "…"
    # 其次在空格处截断（英文）
    idx = cut.rfind(" ")
    if idx >= limit * 0.6:
        return cut[:idx].rstrip() + "…"
    return cut.rstrip() + "…"


def is_valid_url(url: str | None) -> bool:
    return bool(url) and re.match(r"^https?://[^\s]+$", str(url).strip(), re.I) is not None


# ---------------------------------------------------------------------------
# 地区识别
# ---------------------------------------------------------------------------

REGIONS_ORDER = ["全球", "亚洲", "中国", "欧洲", "北美", "拉美", "中东与非洲", "大洋洲", "其他", "未注明"]

# 各地区的拉丁关键词（词边界匹配）+ 中文关键词（子串匹配）
_LATIN_RULES: dict[str, str] = {
    "中国": (
        r"china|mainland china|beijing|shanghai|shenzhen|hangzhou|guangzhou|chengdu|nanjing|wuhan|"
        r"xian|xi'an|suzhou|tianjin|chongqing|zhuhai|xiamen|qingdao|changsha|zhengzhou|dalian|fuzhou|"
        r"hefei|jinan|kunming|guilin|sanya|ningbo|wuxi|foshan|dongguan"
    ),
    "亚洲": (
        r"asia|apac|asia[ -]pacific|\baspac\b|japan|tokyo|osaka|singapore|south korea|korea|seoul|"
        r"india|bangalore|bengaluru|mumbai|delhi|new delhi|hyderabad|pune|chennai|gurgaon|noida|"
        r"indonesia|jakarta|thailand|bangkok|vietnam|ho chi minh|hanoi|philippines|manila|cebu|"
        r"malaysia|kuala lumpur|pakistan|lahore|karachi|islamabad|bangladesh|dhaka|sri lanka|colombo|"
        r"nepal|kathmandu|cambodia|myanmar|mongolia|taiwan|taipei|hong kong|macau|macao"
    ),
    "欧洲": (
        r"europe|european|\bemea\b|\beu\b|united kingdom|england|scotland|wales|\buk\b|london|"
        r"manchester|germany|berlin|munich|france|paris|spain|madrid|barcelona|portugal|lisbon|"
        r"netherlands|amsterdam|poland|warsaw|krakow|italy|milan|rome|sweden|stockholm|switzerland|"
        r"zurich|ireland|dublin|estonia|tallinn|romania|bucharest|ukraine|kyiv|czech|czechia|prague|"
        r"austria|vienna|belgium|brussels|denmark|copenhagen|norway|oslo|finland|helsinki|greece|"
        r"athens|hungary|budapest|serbia|belgrade|bulgaria|sofia|croatia|slovakia|slovenia|lithuania|"
        r"\bcet\b|\bcest\b|warsaw|budapest|prague|bratislava|ljubljana|zagreb|tallinn|riga|vilnius|"
        r"edinburgh|glasgow|birmingham|leeds|bristol|manchester|dublin|cork|helsinki|stockholm|oslo|"
        r"copenhagen|amsterdam|rotterdam|brussels|antwerp|vienna|zurich|geneva|lausanne|milan|turin|"
        r"madrid|barcelona|valencia|lisbon|porto|munich|hamburg|frankfurt|cologne|stuttgart|berlin|"
        r"luxembourg|reykjavik|tallinn|belgrade|bucharest|sofia|athens|nicosia|valletta|monaco|andorra|"
        r"latvia|belarus|moldova|albania|andorra|bosnia|cyprus|faroe islands|gibraltar|guernsey|"
        r"iceland|isle of man|jersey|kosovo|liechtenstein|luxembourg|malta|monaco|montenegro|"
        r"north macedonia|san marino|svalbard|aland"
    ),
    "北美": (
        r"united states|\busa\b|(?<![a-z])u\.?s\.?(?![a-z])|canada|north america|"
        r"california|new york|texas|florida|washington|seattle|boston|chicago|austin|denver|atlanta|"
        r"san francisco|san diego|los angeles|silicon valley|bay area|philadelphia|phoenix|dallas|"
        r"houston|miami|toronto|vancouver|montreal|ontario|quebec|new jersey|virginia|massachusetts|"
        r"illinois|oregon|colorado|north carolina|pennsylvania|ohio|michigan|minnesota|utah|arizona|"
        r"tennessee|maryland|wisconsin|missouri|indiana|connecticut|memphis|nashville|calgary|ottawa|"
        r"edmonton|winnipeg|halifax|salt lake city|raleigh|charlotte|detroit|minneapolis|orlando|tampa|"
        r"las vegas|portland|sacramento|st\.? louis|kansas city|columbus|cincinnati|cleveland|pittsburgh|"
        r"baltimore|milwaukee|indianapolis|san antonio|san jose|oakland|new orleans|salt lake|alberta|"
        r"british columbia|manitoba|saskatchewan|nova scotia"
    ),
    "拉美": (
        r"latin america|latam|south america|central america|caribbean|brazil|mexico|argentina|colombia|"
        r"chile|peru|costa rica|uruguay|venezuela|ecuador|bolivia|paraguay|guatemala|panama|"
        r"dominican republic|jamaica|honduras|nicaragua|el salvador|cuba|puerto rico|bahamas|barbados|"
        r"belize|haiti|trinidad|anguilla|antigua|aruba|bermuda|cayman|dominica|grenada|guyana|"
        r"montserrat|sint eustatius|saint kitts|saint lucia|saint vincent|suriname|turks and caicos|"
        r"virgin islands|falkland"
    ),
    "中东与非洲": (
        r"middle east|africa|african|\buae\b|united arab emirates|dubai|abu dhabi|israel|tel aviv|"
        r"turkey|türkiye|istanbul|saudi|riyadh|qatar|doha|kuwait|bahrain|oman|jordan|lebanon|iraq|iran|"
        r"egypt|cairo|nigeria|lagos|kenya|nairobi|south africa|cape town|johannesburg|morocco|"
        r"casablanca|ghana|accra|ethiopia|tanzania|uganda|rwanda|tunisia|algeria|angola|botswana|"
        r"cameroon|ivory coast|madagascar|malawi|mali|mauritius|mozambique|namibia|senegal|zambia|zimbabwe|"
        r"liberia|sierra leone|togo|benin|burkina faso|gambia|guinea|niger|chad|sudan|somalia|congo|"
        r"gabon|lesotho|eswatini|djibouti|eritrea|libya|mauritania"
    ),
    "大洋洲": (
        r"australia|new zealand|oceania|\banz\b|sydney|melbourne|brisbane|perth|adelaide|canberra|"
        r"auckland|wellington|hobart|darwin|gold coast"
    ),
}

_CN_RULES: dict[str, str] = {
    "中国": "中国|国内|大陆|北京|上海|深圳|杭州|广州|成都|南京|武汉|西安|苏州|天津|重庆|珠海|厦门|青岛|长沙|郑州|大连|福州",
    "亚洲": "亚洲|亚太|东南亚|东亚|南亚|日本|东京|新加坡|韩国|首尔|印度|印尼|印度尼西亚|泰国|越南|菲律宾|马来西亚|巴基斯坦|孟加拉|尼泊尔|斯里兰卡|柬埔寨|缅甸|蒙古|台湾|香港|澳门",
    "欧洲": "欧洲|英国|德国|法国|西班牙|葡萄牙|荷兰|波兰|意大利|瑞典|瑞士|爱尔兰|乌克兰|捷克|奥地利|比利时|丹麦|挪威|芬兰|希腊|匈牙利|塞尔维亚|保加利亚|克罗地亚|斯洛伐克|斯洛文尼亚|立陶宛|拉脱维亚|白俄罗斯|摩尔多瓦|阿尔巴尼亚|冰岛|卢森堡|马耳他|摩纳哥|爱沙尼亚|罗马尼亚",
    "北美": "美国|加拿大|北美",
    "拉美": "拉美|拉丁美洲|南美|中美|加勒比|巴西|墨西哥|阿根廷|哥伦比亚|智利|秘鲁|哥斯达黎加|乌拉圭|委内瑞拉|厄瓜多尔|玻利维亚|巴拉圭|危地马拉|巴拿马",
    "中东与非洲": "中东|非洲|迪拜|阿联酋|以色列|土耳其|沙特|卡塔尔|约旦|黎巴嫩|埃及|尼日利亚|肯尼亚|南非|摩洛哥|加纳|埃塞俄比亚|坦桑尼亚|乌干达|卢旺达|突尼斯|阿尔及利亚",
    "大洋洲": "澳洲|澳大利亚|新西兰|大洋洲",
}

_LATIN_RE = {k: re.compile(r"(?<![a-z])(?:" + v + r")(?![a-z])", re.I) for k, v in _LATIN_RULES.items()}
_CN_RE = {k: re.compile(v) for k, v in _CN_RULES.items()}

_GLOBAL_RE = re.compile(
    r"(?<![a-z])(?:worldwide|anywhere|any location|all locations|all countries|global|globally|"
    r"international|everywhere|work from anywhere|remote worldwide|earth)(?![a-z])|"
    r"全球|不限地区|世界各地|任意地点|不限",
    re.I,
)
_REMOTE_ONLY_RE = re.compile(
    r"^(?:remote|fully remote|100% remote|remote only|remote[- ]first|work from home|wfh|anywhere in the world)$",
    re.I,
)
_UNKNOWN_RE = re.compile(r"^(?:|n/?a|none|unknown|not specified|not available|-|—)$", re.I)

_MESO_ORDER = ["亚洲", "中国", "欧洲", "北美", "拉美", "中东与非洲", "大洋洲"]


def detect_regions(location: str | None) -> list[str]:
    """把来源的地点文本映射到统一地区列表。"""
    raw = clean_text(location)
    found: list[str] = []
    if not raw or _UNKNOWN_RE.match(raw):
        return ["未注明"]
    for region in ["中国", "亚洲", "欧洲", "北美", "拉美", "中东与非洲", "大洋洲"]:
        if _LATIN_RE[region].search(raw) or _CN_RE[region].search(raw):
            if region not in found:
                found.append(region)
    # 中国同时属于亚洲
    if "中国" in found and "亚洲" not in found:
        found.append("亚洲")
    ordered = [r for r in _MESO_ORDER if r in found]
    if ordered:
        return ordered
    if _GLOBAL_RE.search(raw) or _REMOTE_ONLY_RE.match(raw):
        return ["全球"]
    return ["其他"]


# ---------------------------------------------------------------------------
# 中文类别归类
# ---------------------------------------------------------------------------

CATEGORY_ORDER = [
    "技术研发", "设计", "产品与项目", "市场与增长", "销售与商务", "内容与写作",
    "客户支持", "运营", "人力资源", "财务与法务", "教育", "医疗健康", "其他",
    "社区招聘 / 接单",
]

_CATEGORY_PATTERNS: dict[str, str] = {
    "技术研发": (
        r"software|developer|\bdev(elopment)?\b|programming|information technology|\bit\b|\btech\b|"
        r"engineering|engineer|data science|data engineer|data analyst|analytics|data\b|devops|sysadmin|"
        r"system admin|\bqa\b|quality assurance|security|infosec|machine learning|artificial intelligence|"
        r"\bai\b|\bllm\b|web|frontend|front[- ]end|backend|back[- ]end|full[- ]?stack|mobile|android|"
        r"\bios\b|python|javascript|typescript|\bjava\b|golang|\brust\b|ruby|\bphp\b|node(?:js)?|c\+\+|"
        r"cloud|aws|azure|\bgcp\b|database|network|automation|game|blockchain|web3|\bsre\b|computer|"
        r"electron|site reliability|platform|integration"
    ),
    "产品与项目": r"product|project|program management|scrum|agile|\bpm\b|program manager",
    "设计": r"design|\bux\b|\bui\b|graphic|illustrat|creative|brand|motion|animation",
    "财务与法务": (
        r"financ|account|bookkeep|payment|tax\b|\btax\b|audit|legal|lawyer|counsel|compliance|"
        r"paralegal|payroll|insurance|underwrit"
    ),
    "人力资源": r"human resources|\bhr\b|recruit|talent|people ops|personnel",
    "客户支持": (
        r"customer (?:service|support|success|care|experience)|customer success|technical support|"
        r"support|call center|helpdesk|help desk|client success|client support|moderator"
    ),
    "市场与增长": (
        r"marketing|growth|\bseo\b|\bsem\b|social media|advertis|\bads\b|paid media|\bppc\b|branding|"
        r"influencer|community|email marketing|digital marketing|public relations|\bpr\b|affiliate"
    ),
    "销售与商务": (
        r"\bsales\b|business development|\bbd\b|account executive|partnership|revenue|\bsdr\b|\bbdr\b|"
        r"presales|pre[- ]sales|business\b"
    ),
    "内容与写作": (
        r"writ|writer|content|copywrit|editor|translat|proofread|journalis|blog|video|youtube|script|"
        r"podcast|storytell"
    ),
    "教育": r"education|teacher|tutor|teaching|instructor|curriculum|coach|mentor",
    "医疗健康": r"health|medical|nurse|clinical|pharma|therapy|therapist|psycholog|dental|veterinar",
    "运营": (
        r"operation|admin|administrative|logistics|supply chain|office manager|facilit|procurement|"
        r"coordinator|assistant|data entry|virtual assistant|executive assistant|receptionist"
    ),
}
_CAT_RE = {k: re.compile(v, re.I) for k, v in _CATEGORY_PATTERNS.items()}
_HINT_ORDER = [
    "技术研发", "产品与项目", "设计", "财务与法务", "人力资源", "客户支持",
    "市场与增长", "销售与商务", "内容与写作", "教育", "医疗健康", "运营",
]
_TEXT_ORDER = [
    "设计", "产品与项目", "财务与法务", "人力资源", "客户支持", "市场与增长",
    "销售与商务", "内容与写作", "教育", "医疗健康", "运营", "技术研发",
]


def _match_category(text: str, order: list[str]) -> str | None:
    if not text:
        return None
    for cat in order:
        if _CAT_RE[cat].search(text):
            return cat
    return None


def infer_category(
    hints: list[str] | tuple[str, ...] = (),
    title: str = "",
    tags: list[str] | tuple[str, ...] = (),
    *,
    tag_first: bool = False,
) -> str:
    """根据来源分类、标题、标签推断中文岗位类别。"""
    hint_text = " ".join(h.replace("-", " ").replace("_", " ") for h in hints if h)
    # 来源给的是 "Other"/"All others" 等占位词时忽略
    if hint_text and re.fullmatch(r"(?i)\s*(other|others|all others|misc|miscellaneous|various)\s*", hint_text):
        hint_text = ""
    if hint_text:
        c = _match_category(hint_text, _HINT_ORDER)
        if c:
            return c
    if title:
        c = _match_category(title, _TEXT_ORDER)
        if c:
            return c
    if tag_first:
        for t in tags:
            c = _match_category(str(t), _HINT_ORDER)
            if c:
                return c
        return "其他"
    if tags:
        c = _match_category(" ".join(str(t) for t in tags), _TEXT_ORDER)
        if c:
            return c
    return "其他"


# ---------------------------------------------------------------------------
# 薪资
# ---------------------------------------------------------------------------

_CURRENCY_SYMBOL = {
    "USD": "$", "EUR": "€", "GBP": "£", "CAD": "CA$", "AUD": "A$", "NZD": "NZ$",
    "CHF": "CHF ", "JPY": "¥", "CNY": "¥", "RMB": "¥", "INR": "₹", "SGD": "S$",
    "PLN": "zł", "BRL": "R$", "SEK": "kr ", "NOK": "kr ", "DKK": "kr ",
}
_CURRENCY_USD = {
    "USD": 1.0, "EUR": 1.1, "GBP": 1.27, "CAD": 0.73, "AUD": 0.66, "NZD": 0.6,
    "CHF": 1.12, "JPY": 0.0065, "CNY": 0.14, "RMB": 0.14, "INR": 0.012,
    "SGD": 0.74, "PLN": 0.25, "BRL": 0.2, "SEK": 0.095, "NOK": 0.09, "DKK": 0.15,
}
_PERIOD_CN = {
    "yearly": "年", "annual": "年", "annually": "年", "year": "年",
    "monthly": "月", "month": "月",
    "weekly": "周", "week": "周",
    "daily": "天", "day": "天",
    "hourly": "小时", "hour": "小时",
}
_PERIOD_MULT = {
    "yearly": 1, "annual": 1, "annually": 1, "year": 1,
    "monthly": 12, "month": 12, "weekly": 52, "week": 52,
    "daily": 260, "day": 260, "hourly": 2080, "hour": 2080,
}


def _to_float(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        v = float(value)
    else:
        s = str(value).strip().replace(",", "")
        if not s:
            return None
        try:
            v = float(s)
        except ValueError:
            return None
    return v if v > 0 else None


def _fmt_num(v: float) -> str:
    if v >= 1000 or abs(v - round(v)) < 0.05:
        return f"{int(round(v)):,}"
    return f"{v:,.1f}".rstrip("0").rstrip(".")


def format_salary(minv, maxv, currency: str | None, period: str | None) -> str:
    """把结构化薪资格式化为展示文本，如 "$112,000 – $161,000 / 年"。"""
    lo, hi = _to_float(minv), _to_float(maxv)
    if lo is None and hi is None:
        return ""
    code = (currency or "").strip().upper()
    sym = _CURRENCY_SYMBOL.get(code, f"{code} " if code else "")
    part = _PERIOD_CN.get((period or "").strip().lower())
    suffix = f" / {part}" if part else ""
    if lo is not None and hi is not None and abs(hi - lo) > 0.001:
        return f"{sym}{_fmt_num(lo)} – {sym}{_fmt_num(hi)}{suffix}"
    v = hi if hi is not None else lo
    return f"{sym}{_fmt_num(v)}{suffix}"


def estimate_salary_rank(minv, maxv, currency: str | None, period: str | None) -> float:
    """折算成美元年薪上限，用于“薪资优先”排序（仅作估算）。"""
    lo, hi = _to_float(minv), _to_float(maxv)
    v = hi if hi is not None else lo
    if v is None:
        return 0.0
    mult = _PERIOD_MULT.get((period or "").strip().lower(), 1)
    rate = _CURRENCY_USD.get((currency or "").strip().upper(), 1.0)
    return round(v * mult * rate)


def estimate_salary_rank_from_text(text: str | None) -> float:
    """从非结构化薪资文本（如 "$75k - $95k"、"$14 - $20/hour"）粗估美元年薪上限。"""
    t = clean_text(text).lower()
    if not t:
        return 0.0
    mult = 1.0
    if "hour" in t or "/hr" in t or "小时" in t or "时薪" in t:
        mult = 2080
    elif "month" in t or "/mo" in t or "月薪" in t or "/月" in t:
        mult = 12
    elif "week" in t or "/周" in t:
        mult = 52
    elif "day" in t or "/天" in t or "日薪" in t:
        mult = 260
    rate = 1.0
    if "€" in t or "eur" in t:
        rate = 1.1
    elif "£" in t or "gbp" in t:
        rate = 1.27
    elif "ca$" in t or "cad" in t:
        rate = 0.73
    elif "a$" in t or "aud" in t:
        rate = 0.66
    elif "pln" in t or "zł" in t:
        rate = 0.25
    vals: list[float] = []
    for m in re.finditer(r"(\d[\d.,]*)\s*(k|千|万)?", t):
        num, unit = m.group(1), m.group(2)
        if num.endswith((".", ",")):
            num = num[:-1]
        if unit:
            # 欧洲写法 35,3k：单个逗号且后面不超过 2 位视为小数点
            if num.count(",") == 1 and "." not in num and len(num.split(",")[1]) <= 2:
                num = num.replace(",", ".")
            else:
                num = num.replace(",", "")
        else:
            num = num.replace(",", "")
        try:
            v = float(num)
        except ValueError:
            continue
        if unit in ("k", "千"):
            v *= 1000
        elif unit == "万":
            v *= 10000
        if v >= 5:  # 过滤掉 "1-2 年经验" 之类的极小数字；时薪 20 美元等需保留
            vals.append(v)
    if not vals:
        return 0.0
    return round(max(vals) * mult * rate)


def clean_salary(raw: str | None) -> str:
    s = clean_text(raw)
    if not s or s.lower() in {"competitive", "negotiable", "n/a", "none", "-"}:
        return ""
    return s[:80]


def extract_salary_from_post(text: str | None) -> str:
    """从社区帖文本里保守地提取薪资/报酬片段。"""
    s = clean_text(text)
    if not s:
        return ""
    patterns = [
        r"(?:稿费|月薪|日薪|时薪|薪资|薪酬|报酬|待遇|预算|补贴|费用)\s*[:：]?\s*[^\s，。；;、|｜\d]{0,4}\d[^\s，。；;、|｜]{0,16}",
        r"\d+(?:\.\d+)?\s*(?:[-–~至到]\s*\d+(?:\.\d+)?)?\s*(?:元|块|k|K|万|美元|USD|\$)\s*(?:/|每)\s*(?:篇|天|小时|时|月|年|周|条)",
    ]
    for pat in patterns:
        m = re.search(pat, s)
        if m:
            return m.group(0).strip()[:40]
    return ""


# ---------------------------------------------------------------------------
# 标签
# ---------------------------------------------------------------------------

_TAG_STOPWORDS = {
    "full time", "full-time", "fulltime", "part time", "part-time", "parttime", "contract",
    "contractor", "freelance", "digital nomad", "remote", "remote work", "work from home",
    "worldwide", "anywhere", "employee", "exec", "senior", "junior", "mid-level", "entry level",
    "job", "jobs", "hiring", "other", "misc", "saas", "b2b", "b2c", "startup", "full-time job",
    "permanent", "temporary", "internship", "intern", "temporary", "technologies", "tech",
}


def clean_tags(tags, limit: int = 6) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    if isinstance(tags, str):
        tags = [t for t in re.split(r"[,，/|]", tags)]
    for raw in tags or []:
        t = clean_text(str(raw)).strip(" #").lower()
        t = re.sub(r"\s+", " ", t)
        if not t or len(t) > 32 or t in _TAG_STOPWORDS or t in seen:
            continue
        seen.add(t)
        out.append(t)
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------------------
# 跨来源去重
# ---------------------------------------------------------------------------

_COMPANY_SUFFIX = re.compile(
    r"\b(inc|inc\.|llc|l\.l\.c\.?|ltd|ltd\.|limited|gmbh|corp|corp\.|corporation|co\.|company|plc|bv|ag|sarl|srl|pty)\b",
    re.I,
)
_DEDUP_NOISE = re.compile(
    r"\b(remote|fully remote|work from home|wfh|anywhere|worldwide|full[- ]?time|part[- ]?time|"
    r"contract|contractor|freelance|m/f/d|m/w/d|f/m/d|all genders|all gender|usa|us|uk|eu|emea|"
    r"hybrid|on[- ]site)\b",
    re.I,
)
_BRACKETS = re.compile(r"[\(\[\{（【\)\]\}）】]")


def _key_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = _BRACKETS.sub(" ", s)  # 只去括号本身、保留括号内限定词（如 Mexico、GCP），避免把不同岗位合并
    s = _DEDUP_NOISE.sub(" ", s)
    s = re.sub(r"[^\w\u4e00-\u9fff]+", "", s, flags=re.UNICODE)
    return s


def dedup_key(title: str, company: str) -> str:
    """跨来源去重键：规范化后的（公司, 标题）。任一缺失则返回空串（不去重）。"""
    t = _key_text(title)
    c = _COMPANY_SUFFIX.sub(" ", unicodedata.normalize("NFKC", company or "").lower())
    c = _key_text(c)
    if not t or not c:
        return ""
    return hashlib.sha1(f"{c}|{t}".encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------
# 规范化构建单个岗位
# ---------------------------------------------------------------------------

JOB_FIELDS = (
    "uid", "source", "source_id", "title", "company", "location", "regions", "salary",
    "has_salary", "salary_rank", "category", "tags", "url", "apply_url", "published_at",
    "expires_at", "description", "snippet", "dedup_key", "origin",
)


def build_job(
    *,
    source: str,
    source_id: str,
    title: str,
    company: str,
    location: str = "",
    location_count: int = 0,
    salary: str = "",
    salary_rank: float = 0.0,
    category_hints=(),
    category_override: str | None = None,
    tags=(),
    url: str,
    apply_url: str = "",
    published_at: datetime | None = None,
    expires_at: datetime | None = None,
    description: str = "",
    origin: str = "direct",
    tag_first: bool = False,
) -> dict:
    """把来源字段统一成入库结构。"""
    title_c = clean_text(unescape_text(title))
    company_c = clean_text(unescape_text(company)) or "未注明"
    location_raw = clean_text(unescape_text(location))
    regions = detect_regions(location_raw)
    if location_count > 5:
        names = [r for r in regions if r not in ("其他", "未注明")]
        location_display = f"{'、'.join(names) or '多国/地区'}（{location_count} 个国家/地区）"
    else:
        location_display = location_raw or "未注明"

    desc_text = strip_html(description)
    if len(desc_text) > DESCRIPTION_MAX_CHARS:
        desc_text = desc_text[:DESCRIPTION_MAX_CHARS].rstrip() + "…"
    snippet = make_snippet(desc_text)

    tag_list = clean_tags(tags)
    category = category_override or infer_category(category_hints, title_c, tag_list, tag_first=tag_first)
    salary_c = clean_salary(unescape_text(salary))
    url_c = str(url).strip()
    apply_c = str(apply_url).strip() or url_c

    return {
        "uid": f"{source}:{source_id}",
        "source": source,
        "source_id": str(source_id),
        "title": title_c,
        "company": company_c,
        "location": location_display,
        "regions": regions,
        "salary": salary_c,
        "has_salary": 1 if salary_c else 0,
        "salary_rank": float(salary_rank or 0.0),
        "category": category,
        "tags": tag_list,
        "url": url_c,
        "apply_url": apply_c,
        "published_at": to_iso_utc(published_at),
        "expires_at": to_iso_utc(expires_at) if expires_at else None,
        "description": desc_text,
        "snippet": snippet,
        "dedup_key": dedup_key(title_c, company_c),
        "origin": origin,
    }
