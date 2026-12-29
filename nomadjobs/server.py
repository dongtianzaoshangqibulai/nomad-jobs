"""本地轻量静态服务器（仅标准库），用于预览 web/ 目录。"""

from __future__ import annotations

import functools
import http.server
from pathlib import Path

from .config import DATASET_PATH, WEB_DIR


class _Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # 本地预览时禁用缓存，保证抓取完刷新即可看到最新数据
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        super().end_headers()

    def log_message(self, fmt, *args):  # noqa: A003
        if not getattr(self.server, "quiet", False):
            super().log_message(fmt, *args)


class LocalServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def make_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    directory: Path | str | None = None,
    quiet: bool = False,
) -> LocalServer:
    directory = str(directory or WEB_DIR)
    handler = functools.partial(_Handler, directory=directory)
    srv = LocalServer((host, port), handler)
    srv.quiet = quiet  # type: ignore[attr-defined]
    return srv


def serve(host: str = "127.0.0.1", port: int = 8000, directory: Path | str | None = None, quiet: bool = False) -> None:
    if not Path(DATASET_PATH).exists():
        print("⚠ 还没有生成数据集，请先运行：python3 -m nomadjobs fetch")
    srv = make_server(host, port, directory, quiet=quiet)
    actual_port = srv.server_address[1]
    shown_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    print(f"游民岗本地预览已启动：http://{shown_host}:{actual_port}/")
    print("按 Ctrl+C 停止。")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止本地服务。")
    finally:
        srv.server_close()
