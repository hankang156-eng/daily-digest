"""NYT backfill falls back to Article Search when the Archive month is unavailable.

NYT publishes each month's Archive file some time after the month is under way;
until then the request 403s (a Cloud Storage AccessDenied). A backfill of a date
earlier in the current month used to come back with an empty NYT section. The
fallback pulls the same window, day by day, from Article Search, whose docs share
the Archive schema (type_of_material, print_page, word_count, abstract).
"""

import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.rankers import nyt_wsj_rss_ranker as ranker


def _doc(day, n, material="News"):
    return {
        "headline": {"main": f"Story {day} #{n}"},
        "web_url": f"https://www.nytimes.com/{day.replace('-', '/')}/world/story-{n}.html",
        "pub_date": f"{day}T14:00:00Z",
        "type_of_material": material,
        "section_name": "World",
        "subsection_name": "",
        "abstract": f"Abstract {n}",
        "word_count": 900,
        "print_section": "A",
        "print_page": "1" if n == 0 else "",
        "byline": {"original": "By A Reporter"},
        "keywords": [],
    }


class _Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise ranker.requests.HTTPError(f"{self.status_code} Client Error")

    def json(self):
        return self._payload


def _search_payload(docs, hits):
    return {"status": "OK", "response": {"docs": docs, "metadata": {"hits": hits}}}


class ArticleSearchFallbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patches = [
            mock.patch.object(ranker, "ARCHIVE_CACHE_DIR", Path(self.tmp.name)),
            mock.patch.object(ranker, "_throttle_search"),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def _search_get(self, docs_by_day):
        """A fake requests.get serving Article Search pages of 10 per day."""
        calls = []

        def get(url, params=None, timeout=None):
            calls.append((url, dict(params or {})))
            assert "articlesearch" in url, url
            begin = params["begin_date"]
            day = f"{begin[:4]}-{begin[4:6]}-{begin[6:]}"
            docs = docs_by_day.get(day, [])
            page = int(params.get("page", 0))
            return _Response(_search_payload(docs[page * 10:(page + 1) * 10], len(docs)))

        return get, calls

    def test_unavailable_month_uses_article_search_for_each_window_day(self):
        news_date = dt.date(2026, 12, 5)
        docs = {f"2026-12-0{d}": [_doc(f"2026-12-0{d}", 0)] for d in (3, 4, 5)}
        get, calls = self._search_get(docs)
        with mock.patch.object(ranker, "_load_archive_month", return_value=None), \
                mock.patch.object(ranker.requests, "get", side_effect=get):
            out = ranker.archive_candidates(news_date, "key")

        self.assertEqual(sorted(c.published_date for c in out), ["2026-12-03", "2026-12-04", "2026-12-05"])
        self.assertEqual(sorted(p["begin_date"] for _, p in calls), ["20261203", "20261204", "20261205"])
        self.assertTrue(all(p["begin_date"] == p["end_date"] for _, p in calls))
        # Same scoring inputs as Archive docs: prominence comes from print_page.
        self.assertTrue(all(c.prominence == 10.0 for c in out))

    def test_available_month_never_calls_article_search(self):
        news_date = dt.date(2026, 11, 20)
        with mock.patch.object(ranker, "_load_archive_month", return_value=[_doc("2026-11-20", 0)]), \
                mock.patch.object(ranker.requests, "get") as get:
            out = ranker.archive_candidates(news_date, "key")
        get.assert_not_called()
        self.assertEqual(len(out), 1)

    def test_only_the_unavailable_month_falls_back(self):
        # Window 2026-11-30 .. 2026-12-02 straddles the month boundary.
        news_date = dt.date(2026, 12, 2)

        def load(year, month, api_key):
            return [_doc("2026-11-30", 0)] if month == 11 else None

        docs = {"2026-12-01": [_doc("2026-12-01", 0)], "2026-12-02": [_doc("2026-12-02", 0)]}
        get, calls = self._search_get(docs)
        with mock.patch.object(ranker, "_load_archive_month", side_effect=load), \
                mock.patch.object(ranker.requests, "get", side_effect=get):
            out = ranker.archive_candidates(news_date, "key")

        self.assertEqual(sorted(p["begin_date"] for _, p in calls), ["20261201", "20261202"])
        self.assertEqual(sorted(c.published_date for c in out), ["2026-11-30", "2026-12-01", "2026-12-02"])

    def test_paginates_until_hits_are_exhausted(self):
        day = "2026-12-05"
        docs = {day: [_doc(day, n) for n in range(25)]}
        get, calls = self._search_get(docs)
        with mock.patch.object(ranker.requests, "get", side_effect=get):
            got = ranker._search_day_docs(dt.date(2026, 12, 5), "key")
        self.assertEqual(len(got), 25)
        self.assertEqual([p["page"] for _, p in calls], [0, 1, 2])

    def test_complete_past_day_is_cached(self):
        day = dt.date.today() - dt.timedelta(days=10)
        docs = {day.isoformat(): [_doc(day.isoformat(), 0)]}
        get, calls = self._search_get(docs)
        with mock.patch.object(ranker.requests, "get", side_effect=get):
            first = ranker._search_day_docs(day, "key")
            second = ranker._search_day_docs(day, "key")
        self.assertEqual(first, second)
        self.assertEqual(len(calls), 1)

    def test_failed_search_is_not_cached_and_returns_none(self):
        day = dt.date.today() - dt.timedelta(days=10)
        with mock.patch.object(ranker.requests, "get", return_value=_Response({}, status=500)):
            self.assertIsNone(ranker._search_day_docs(day, "key"))
        self.assertEqual(list(Path(self.tmp.name).rglob("*.json")), [])


if __name__ == "__main__":
    unittest.main()
