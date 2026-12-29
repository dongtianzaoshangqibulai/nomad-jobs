"""命令行入口：fetch / build / serve / status。"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import __version__, db
from .config import (
    DATASET_PATH,
    DB_PATH,
    HIMALAYAS_PAGES_DEFAULT,
    JOBICY_COUNT_DEFAULT,
    MAX_AGE_DAYS,
)
from .pipeline import build_from_db, run_fetch
from .server import serve as run_server
from .sources import SOURCES


def _cmd_fetch(args: argparse.Namespace) -> int:
    print(f"开始抓取公开岗位（{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}）…")
    results = run_fetch(
        DB_PATH,
        only=args.source,
        himalayas_pages=args.himalayas_pages,
        jobicy_count=args.jobicy_count,
    )
    failed = [r for r in results if not r["ok"]]
    ok = [r for r in results if r["ok"]]
    print(f"抓取结束：成功 {len(ok)} 个来源" + (f"，失败 {len(failed)} 个（{'、'.join(r['name'] for r in failed)}）" if failed else ""))
    if not args.no_build:
        build_from_db(DB_PATH)
    return 0 if ok else 1


def _cmd_build(args: argparse.Namespace) -> int:
    build_from_db(DB_PATH)
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    run_server(host=args.host, port=args.port, quiet=args.quiet)
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    if not Path(DB_PATH).exists():
        print("数据库不存在，先运行：python3 -m nomadjobs fetch")
        return 1
    conn = db.connect(DB_PATH)
    try:
        total = db.total_count(conn)
        counts = db.counts_by_source(conn)
        runs = db.latest_runs(conn)
    finally:
        conn.close()
    print(f"游民岗 v{__version__} · 数据库 {DB_PATH}")
    print(f"库内岗位总数：{total}")
    for meta in SOURCES:
        sid = meta["id"]
        run = runs.get(sid)
        status = "尚无记录"
        if run:
            mark = "✓" if run["ok"] else "✗"
            status = f"{mark} {run['finished_at']} 获取 {run['fetched']} / 新增 {run['inserted']} / 更新 {run['updated']}"
            if run["note"]:
                status += f" — {run['note']}"
        print(f"  - {meta['name']:<16} 入库 {counts.get(sid, 0):>5} 条 | 最近：{status}")
    if Path(DATASET_PATH).exists():
        st = Path(DATASET_PATH).stat()
        mtime = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        print(f"静态数据集：{DATASET_PATH}（{st.st_size / 1024:.0f} KB，生成于 {mtime}）")
    else:
        print("静态数据集尚未生成，运行 python3 -m nomadjobs build")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="nomadjobs",
        description="游民岗 · 远程 / 数字游民岗位聚合（抓取公开来源 → 去重 → 静态中文站点）",
    )
    p.add_argument("--version", action="version", version=f"nomadjobs {__version__}")
    sub = p.add_subparsers(dest="command")

    pf = sub.add_parser("fetch", help="抓取所有（或指定）公开来源并生成静态数据集")
    pf.add_argument("--source", action="append", choices=[s["id"] for s in SOURCES], help="只抓取指定来源，可重复")
    pf.add_argument("--himalayas-pages", type=int, default=HIMALAYAS_PAGES_DEFAULT, help="Himalayas 最多抓取页数（每页 20 条）")
    pf.add_argument("--jobicy-count", type=int, default=JOBICY_COUNT_DEFAULT, help="Jobicy 抓取条数")
    pf.add_argument("--no-build", action="store_true", help="只写库，不重新生成静态数据集")
    pf.set_defaults(func=_cmd_fetch)

    pb = sub.add_parser("build", help="仅根据数据库重新生成静态数据集")
    pb.set_defaults(func=_cmd_build)

    ps = sub.add_parser("serve", help="启动本地预览服务器")
    ps.add_argument("--host", default="127.0.0.1", help="监听地址（默认仅本机）")
    ps.add_argument("--port", type=int, default=8000, help="端口（默认 8000）")
    ps.add_argument("--quiet", action="store_true", help="不打印请求日志")
    ps.set_defaults(func=_cmd_serve)

    pt = sub.add_parser("status", help="查看数据库与各来源最近抓取状态")
    pt.set_defaults(func=_cmd_status)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
