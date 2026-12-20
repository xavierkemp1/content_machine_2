import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.request import HTTPRedirectHandler

from content_machine import sourcing


@patch.dict(os.environ, {"CONTENT_X_PROVIDER": "blipbird", "BLIPBIRD_API_KEY": "test",
                         "TWITTERAPI_IO_KEY": "old"}, clear=True)
@patch.object(sourcing, "load_json", return_value={
    "x": {"enabled": True, "accounts": ["@desk"], "min_likes": 5},
})
@patch.object(sourcing, "request_json_with_retries")
class XSourcingTests(unittest.TestCase):
    def test_nested_timeline_respects_threshold_and_lookback(self, request, config):
        post = {"id": "7", "author": {"userName": "desk"}, "text": "news", "likeCount": 8,
                "createdAt": datetime.now(timezone.utc).strftime("%a %b %d %H:%M:%S %z %Y")}
        request.return_value = {"data": {"tweets": [
            post, {**post, "likeCount": 3}, {**post, "createdAt": "Wed Oct 10 20:19:24 +0000 2018"},
        ]}, "has_next_page": True, "next_cursor": "unused"}

        posts = sourcing.fetch_x_posts()
        self.assertEqual([p.source_id for p in posts], ["7"])
        request.assert_called_once()
        req = request.call_args.args[0]
        self.assertEqual(req.full_url, "https://api.blipbird.com/twitter/user/last_tweets?userName=desk")
        self.assertEqual(req.get_header("X-api-key"), "test")
        redirected = HTTPRedirectHandler().redirect_request(req, None, 302, "", {}, "https://other.invalid")
        self.assertFalse(redirected.has_header("X-api-key"))

    def test_missing_key_does_not_borrow_old_credentials(self, request, config):
        del os.environ["BLIPBIRD_API_KEY"]
        self.assertEqual(sourcing.fetch_x_posts(), [])
        request.assert_not_called()

    def test_legacy_flat_results(self, request, config):
        del os.environ["CONTENT_X_PROVIDER"]
        request.return_value = {"tweets": [{"id": "8", "text": "legacy", "likeCount": 10,
                                            "createdAt": datetime.now(timezone.utc).isoformat()}]}
        self.assertEqual(sourcing.fetch_x_posts()[0].source_id, "8")
        req = request.call_args.args[0]
        self.assertEqual(req.host, "api.twitterapi.io")
        self.assertEqual(req.get_header("X-api-key"), "old")
