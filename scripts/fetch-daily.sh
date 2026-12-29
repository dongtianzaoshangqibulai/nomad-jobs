#!/usr/bin/env bash
# 游民岗定时抓取脚本：供 cron 调用（加锁防重入，日志写入 data/fetch.log）
# 用法：scripts/fetch-daily.sh
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1

mkdir -p data
LOG="data/fetch.log"
LOCK="data/.fetch.lock"

# 防止上一轮尚未结束时重复启动
if command -v flock >/dev/null 2>&1; then
  exec 9>"$LOCK"
  if ! flock -n 9; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 上一轮抓取仍在运行，跳过本次" >>"$LOG"
    exit 0
  fi
fi

PYTHON="$(command -v python3 || command -v python)"
if [ -z "${PYTHON:-}" ]; then
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] 找不到 python3" >>"$LOG"
  exit 1
fi

# 日志超过 1 MB 时轮转一份
if [ -f "$LOG" ] && [ "$(wc -c <"$LOG")" -gt 1048576 ]; then
  mv "$LOG" "$LOG.1"
fi

{
  echo "===== [$(date '+%Y-%m-%d %H:%M:%S')] 开始抓取 ====="
  "$PYTHON" -m nomadjobs fetch
  code=$?
  echo "===== [$(date '+%Y-%m-%d %H:%M:%S')] 结束（退出码 $code）====="
  exit $code
} >>"$LOG" 2>&1
