#!/usr/bin/env python3
"""Run the event collector independently of the website, or inspect its receipts."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
from pathlib import Path
import plistlib
import sys
import time

from crawl import ingest, read_json
from render import DATA, PUBLIC, ROOT, export

SNAPSHOT = ROOT / "dist/index.html"


@contextmanager
def lease(name):
    with (DATA / name).open("a+") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def tick():
    # A one-shot timer and the continuous worker can share the same project.
    with lease(".tick.lock") as acquired:
        if not acquired:
            return []
        rows = ingest(DATA, None, 8, 24, 3, due_only=True)
        inputs = [*DATA.glob("*.json"), *(p for p in PUBLIC.rglob("*") if p.is_file()),
                  Path(__file__).with_name("render.py")]
        if not SNAPSHOT.exists() or max(p.stat().st_mtime_ns for p in inputs) >= SNAPSHOT.stat().st_mtime_ns:
            export(SNAPSHOT)
        if rows:
            parsed = sum(row["count"] for row in rows)
            errors = sum(row["status"] == "error" for row in rows)
            print(f"本轮检查 {len(rows)} 个源，解析 {parsed} 条，{errors} 个源失败。", flush=True)
        return rows


def is_active():
    try:
        with (DATA / ".worker.lock").open("r") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
    except FileNotFoundError:
        pass
    return False


def status():
    print("连续采集进程：" + ("运行中" if is_active() else "当前未持锁"))
    runs = read_json(DATA / "health.json", {}).get("runs", [])
    if runs:
        r = runs[-1]
        print(f"最近一轮结束 {r['finishedAt']}，尝试 {r['attempted']}，有活动的源 {r['parsedSources']}，失败 {r['errors']}。")
    sources = read_json(DATA / "health.json", {}).get("sources", [])
    next_dates = [s["nextDue"] for s in sources if s.get("nextDue")]
    if next_dates:
        print("最早计划检查 " + min(next_dates))
    if SNAPSHOT.exists():
        print("离线快照写入 " + datetime.fromtimestamp(SNAPSHOT.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--once", action="store_true", help="Check only due sources, publish changes and exit")
    options.add_argument("--status", action="store_true", help="Show worker lock and latest receipt")
    options.add_argument("--launch-agent", action="store_true", help="Print a macOS launchd plist for this installation")
    args = parser.parse_args()
    if args.launch_agent:
        sys.stdout.buffer.write(plistlib.dumps({"Label": "com.eventatlas.crawler",
            "ProgramArguments": [sys.executable, str(Path(__file__).resolve()), "--once"],
            "RunAtLoad": True, "StartInterval": 60}))
    elif args.status:
        status()
    elif args.once:
        rows = tick()
        return int(bool(rows) and all(row["status"] == "error" for row in rows))
    else:
        with lease(".worker.lock") as acquired:
            if not acquired:
                print("已有采集进程负责本目录。", flush=True)
                return 0
            while True:
                tick()
                time.sleep(60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
