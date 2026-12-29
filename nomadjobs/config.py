"""全局配置：路径、抓取礼貌参数与导出范围。"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
WEB_DIR = ROOT / "web"
DB_PATH = DATA_DIR / "jobs.db"
DATASET_PATH = WEB_DIR / "data" / "jobs.json"

# 自报身份的 UA（不伪装成浏览器；各来源均为公开 API / RSS）
USER_AGENT = (
    "NomadJobsAggregator/1.0 (personal remote-job board; "
    "respects robots.txt and API terms; python-urllib)"
)

DEFAULT_TIMEOUT = 30           # 单次请求超时（秒）
MIN_HOST_INTERVAL = 1.0        # 同一域名两次请求的最小间隔（秒），礼貌限速
MAX_RETRIES = 1                # 仅对网络错误 / 5xx / 429 重试一次

MAX_AGE_DAYS = 60              # 超过 60 天的岗位不再展示
DATASET_LIMIT = 3000           # 导出数据集上限
DESCRIPTION_MAX_CHARS = 4000   # 入库保存的纯文本描述上限
SNIPPET_CHARS = 220            # 卡片摘要长度

HIMALAYAS_PAGES_DEFAULT = 10   # Himalayas 每次最多抓取的页数（每页 20 条）
JOBICY_COUNT_DEFAULT = 50      # Jobicy 每次抓取条数
