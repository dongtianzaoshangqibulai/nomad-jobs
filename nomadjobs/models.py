"""抓取上下文与结果的数据结构。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SourceResult:
    jobs: list[dict] = field(default_factory=list)
    note: str = ""


@dataclass
class FetchContext:
    """传给各来源 fetch() 的上下文。

    existing: 数据库里该来源已有的 uid 集合（用于增量抓取提前停止）
    options:  可调参数（如 himalayas_pages、jobicy_count）
    """

    existing: set[str] = field(default_factory=set)
    options: dict = field(default_factory=dict)
