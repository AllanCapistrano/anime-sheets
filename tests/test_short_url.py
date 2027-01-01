from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pyshorteners.exceptions import ShorteningErrorException

from services import shortUrl


class ShortUrlTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cache = Path(directory.name) / "cache" / "bitly.sqlite3"
        self.url = "https://example.org/episode?id=84"
        self.token = "test-account-a"
        self.enter_patch(patch.object(shortUrl, "BITLY_TOKEN", self.token))
        self.enter_patch(patch.object(shortUrl, "CACHE_PATH", self.cache, create=True))
        self.factory = self.enter_patch(patch.object(shortUrl.pyshorteners, "Shortener"))
        self.shorten = self.factory.return_value.bitly.short
        self.shorten.return_value = "https://bit.ly/first"

    def enter_patch(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def test_reuses_successful_result_without_storing_token_or_original_url(self):
        self.assertEqual(shortUrl.shorten_url(self.url), "https://bit.ly/first")
        self.assertEqual(shortUrl.shorten_url(self.url), "https://bit.ly/first")
        self.shorten.assert_called_once_with(self.url)
        data = self.cache.read_bytes()
        self.assertNotIn(self.url.encode(), data)
        self.assertNotIn(self.token.encode(), data)

    def test_separates_urls_and_tokens(self):
        self.shorten.side_effect = ["first", "second", "third"]
        self.assertEqual(shortUrl.shorten_url(self.url), "first")
        self.assertEqual(shortUrl.shorten_url(self.url + "&page=2"), "second")
        with patch.object(shortUrl, "BITLY_TOKEN", "test-account-b"):
            self.assertEqual(shortUrl.shorten_url(self.url), "third")
        self.assertEqual(shortUrl.shorten_url(self.url), "first")
        self.assertEqual(self.shorten.call_count, 3)

    def test_no_token_skips_cache_and_api(self):
        for token in (None, "", "   "):
            with patch.object(shortUrl, "BITLY_TOKEN", token):
                self.assertEqual(shortUrl.shorten_url(self.url), self.url)
        self.factory.assert_not_called()
        self.assertFalse(self.cache.exists())

    def test_does_not_cache_errors(self):
        self.shorten.side_effect = [ShorteningErrorException("limit"), "ok"]
        with self.assertRaises(ShorteningErrorException):
            shortUrl.shorten_url(self.url)
        self.assertEqual(shortUrl.shorten_url(self.url), "ok")
        self.assertEqual(shortUrl.shorten_url(self.url), "ok")
        self.assertEqual(self.shorten.call_count, 2)

    def test_unusable_cache_does_not_repeat_the_request(self):
        self.cache.parent.mkdir()
        self.cache.write_bytes(b"not a database")
        self.assertEqual(shortUrl.shorten_url(self.url), "https://bit.ly/first")
        self.shorten.assert_called_once_with(self.url)
        self.assertEqual(self.cache.read_bytes(), b"not a database")
