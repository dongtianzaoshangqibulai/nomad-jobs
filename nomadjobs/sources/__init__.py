"""数据源注册表。"""

from __future__ import annotations

from types import ModuleType

from . import eleduck, himalayas, jobicy, remoteok, remotive, workingnomads

MODULES: list[ModuleType] = [remotive, remoteok, himalayas, workingnomads, jobicy, eleduck]
SOURCES: list[dict] = [m.SOURCE for m in MODULES]
MODULE_BY_ID: dict[str, ModuleType] = {m.SOURCE["id"]: m for m in MODULES}
SOURCE_NAMES: dict[str, str] = {m.SOURCE["id"]: m.SOURCE["name"] for m in MODULES}

# 评估过但未收录的来源（会在站点页脚说明原因）
EXCLUDED_SOURCES: list[dict] = [
    {
        "id": "weworkremotely",
        "name": "We Work Remotely",
        "homepage": "https://weworkremotely.com",
        "reason": "站点启用了 Cloudflare 人机验证（RSS 与 robots.txt 均返回 403 验证页），按合规原则不绕过、暂不收录。",
    }
]
