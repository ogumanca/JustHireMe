import unittest
from unittest.mock import AsyncMock, patch

import httpx

from discovery.sources import custom


class ConnectorPages(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        guarded = self.enterContext(patch.object(custom, "guarded_async_client"))
        self.guarded = guarded
        self.client = guarded.return_value.__aenter__.return_value
        self.sleep = self.enterContext(patch.object(custom.asyncio, "sleep", new_callable=AsyncMock))
        self.config = {
            "url": "https://board.example/jobs",
            "params": {"include": "description"},
            "items_path": "jobs",
            "next_path": "next",
            "fields": {"posted_date": "published_at", "budget": "salary.label"},
        }
        self.row = {
            "title": "Frontend Engineer",
            "company": "Pinebeam Labs",
            "url": "https://board.example/jobs/engineer",
            "description": "Build accessible dashboards with JavaScript and design tests.",
            "salary": {"label": "$90,000 a year"},
        }

    def response(self, rows, link=None, status=200):
        return httpx.Response(
            status, request=httpx.Request("GET", self.config["url"]),
            json={"jobs": rows, "next": link},
        )

    async def test_short_pages_keep_continuation_and_drop_stale_or_invalid_rows(self):
        link = "/jobs?page=2&snapshot=release&continuation=token"
        self.client.get.side_effect = [
            self.response([{}, {**self.row, "published_at": "2000-01-01T00:00:00Z"}], link),
            self.response([self.row]),
        ]
        rows = await custom.scrape_custom_connector(self.config)
        self.assertEqual([row["url"] for row in rows], [self.row["url"]])
        self.assertEqual(rows[0]["budget"], "$90,000 a year")
        self.client.get.assert_awaited_with("https://board.example" + link)
        self.assertFalse(self.guarded.call_args.kwargs["follow_redirects"])
        self.sleep.assert_awaited_once()

    async def test_no_opt_in_still_reads_only_one_page(self):
        self.config.pop("next_path")
        self.client.get.return_value = self.response([self.row], "/jobs?page=2")
        self.assertEqual(len(await custom.scrape_custom_connector(self.config)), 1)
        self.client.get.assert_awaited_once()
        self.assertTrue(self.guarded.call_args.kwargs["follow_redirects"])

    async def test_rejects_unexpected_destinations(self):
        for link in ("//other.example/jobs?q=1", "/elsewhere?q=1", "https://other.example/jobs", 42):
            self.client.get.reset_mock()
            self.client.get.return_value = self.response([self.row], link)
            with self.assertRaises(ValueError):
                await custom.scrape_custom_connector(self.config)
            self.client.get.assert_awaited_once()

    async def test_stale_snapshot_discards_partial_batch(self):
        self.client.get.side_effect = [self.response([self.row], "/jobs?page=2"), self.response([], status=409)]
        with self.assertRaises(httpx.HTTPStatusError):
            await custom.scrape_custom_connector(self.config)

    async def test_caps_rows_across_pages(self):
        with patch.object(custom, "CONNECTOR_MAX_ITEMS", 2):
            self.client.get.side_effect = [
                self.response([self.row], "/jobs?page=2"),
                self.response([self.row, self.row], "/jobs?page=3"),
            ]
            self.assertEqual(len(await custom.scrape_custom_connector(self.config)), 2)
            self.assertEqual(self.client.get.await_count, 2)

    async def test_repeated_continuation_does_not_repeat_requests(self):
        self.client.get.return_value = self.response([self.row], "/jobs?page=2")
        with self.assertRaises(ValueError):
            await custom.scrape_custom_connector(self.config)
        self.assertEqual(self.client.get.await_count, 2)

    async def test_explicit_limit_can_read_past_a_full_hundred_row_page(self):
        self.config["max_items"] = 150
        self.client.get.side_effect = [
            self.response([{}] * 100, "/jobs?page=2&snapshot=release"),
            self.response([self.row]),
        ]
        rows = await custom.scrape_custom_connector(self.config)
        self.assertEqual([row["url"] for row in rows], [self.row["url"]])
        self.assertEqual(self.client.get.await_count, 2)
