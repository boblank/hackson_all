from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import crawl
import render
import worker


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        self.start = datetime(2026, 12, 8, tzinfo=timezone.utc)
        sources = crawl.read_json(crawl.DATA / "sources.json", [])
        self.ces = next(s for s in sources if s["id"] == "ces")
        crawl.save_json(self.data / "sources.json", [self.ces])

    def run_at(self, minutes, html=None):
        def reader(source, timeout):
            if html is None:
                raise OSError("offline")
            return lambda url: html
        return crawl.ingest(self.data, None, 1, 10, 1, reader, self.start + timedelta(minutes=minutes), due_only=True)

    def test_restart_skips_early_runs_recovers_and_resets_backoff(self):
        self.assertEqual(self.run_at(0)[0]["consecutiveFailures"], 1)
        self.assertEqual(self.run_at(29), [])
        second = self.run_at(30)[0]
        self.assertEqual(second["nextDue"], (self.start + timedelta(minutes=90)).isoformat())
        self.assertEqual(self.run_at(89), [])
        result = self.run_at(1000, "CES 2027: Jan. 6-9, 2027")[0]
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["nextDue"], (self.start + timedelta(minutes=2440)).isoformat())
        self.assertEqual(result["consecutiveFailures"], 0)
        self.assertEqual(self.run_at(1000), [])
        state = crawl.read_json(self.data / "health.json", {})
        self.assertEqual(len(state["runs"]), 3)
        self.assertEqual(state["runs"][-1]["addedRecords"], 1)
        self.assertEqual(self.run_at(2440, "CES 2027: Jan. 6-9, 2027")[0]["count"], 1)
        self.assertEqual(crawl.read_json(self.data / "health.json", {})["runs"][-1]["addedRecords"], 0)

    def test_empty_page_can_be_reached_without_parsing_an_event(self):
        source = self.run_at(0, "<title>Landing page</title>")[0]
        self.assertTrue(source["lastReachable"])
        self.assertIsNone(source["lastSuccess"])
        last = crawl.read_json(self.data / "health.json", {})["runs"][-1]
        self.assertEqual((last["reached"], last["parsedSources"], last["errors"]), (1, 0, 0))

    def test_tick_publishes_once_and_recreates_missing_export_without_fetch(self):
        for name, default in (("events", []), ("credits", {}), ("discovered", [])):
            crawl.save_json(self.data / (name + ".json"), default)
        outfile = self.data / "dist/snapshot.html"
        def ingest(*args, **kwargs):
            return self.run_at(0, "CES 2027: Jan. 6-9, 2027")
        with patch.object(worker, "DATA", self.data), patch.object(render, "DATA", self.data), \
             patch.object(worker, "SNAPSHOT", outfile), patch.object(worker, "ingest", ingest):
            with worker.lease(".tick.lock"):
                self.assertEqual(worker.tick(), [])
                self.assertFalse(outfile.exists())
            worker.tick()
            saved = outfile.read_bytes()
            self.assertIn(b'"parsedSources":1', saved)
            self.assertIn(b'"generatedAt":"', saved)
            modified = outfile.stat().st_mtime_ns
            self.assertEqual(worker.tick(), [])
            self.assertEqual(outfile.stat().st_mtime_ns, modified)
            outfile.unlink()
            self.assertEqual(worker.tick(), [])
            self.assertTrue(outfile.exists())

    def test_broken_detail_is_retried_without_starving_other_events(self):
        source = {"id":"demo","name":"Demo","mode":"catalog","category":"hack",
                  "url":"https://example.org","detailPath":"/entry/", "parser":"generic"}
        urls = []
        def reader(url):
            urls.append(url)
            if url == source["url"]:
                return '<a href="/entry/a">A</a><a href="/entry/b">B</a>'
            if url.endswith("/a"):
                raise OSError("temporary error")
            return "<title>B</title>"
        progress = {}
        self.assertEqual(crawl.collect(source, reader, "2026-12-08", 1, progress)[1], "partial")
        self.assertEqual(progress["retryUrls"], ["https://example.org/entry/a"])
        crawl.collect(source, reader, "2026-12-08", 1, progress)
        self.assertEqual(urls[-2:], ["https://example.org/entry/b", "https://example.org/entry/a"])

    def test_engineering_bounty_requires_open_code(self):
        source = {"id":"modelscope-events","url":"https://modelscope.cn/events","category":"hack","mode":"modelscope-list","name":"魔搭"}
        text = ('<a href="/events/1">四足机器人开源悬赏Ongoing机器人运动控制，代码将开源。 报名截止：2027-01-05 Register Now</a>'
                '<a href="/events/2">照片悬赏Ongoing摄影抽奖</a>'
                '<a href="/events/3">开发者大会Ongoing欢迎报名</a>')
        rows = list(crawl.platform_rows(source, crawl.Page(text), "2026-12-08").values())
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["kind"],rows[0]["deadline"]), ("开源工程悬赏", "2027-01-05"))
