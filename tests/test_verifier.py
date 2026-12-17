"""Unit tests for x-follow-verifier (fully mocked, no live network calls)."""

import unittest
from unittest.mock import MagicMock

from x_follow_verifier import XFollowVerifier, extract_x_profile_handle, parse_x_handle


def _mock_response(status_code: int, payload: dict | None = None) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload or {}
    return resp


class TestHandleParsing(unittest.TestCase):
    def test_parse_x_handle(self):
        self.assertEqual(parse_x_handle("@AhmedTebib2596"), "AhmedTebib2596")
        self.assertEqual(parse_x_handle("https://x.com/Crypto_list10?s=20"), "Crypto_list10")
        self.assertEqual(parse_x_handle("twitter.com/Google"), "Google")
        self.assertIsNone(parse_x_handle("https://x.com/explore"))
        self.assertIsNone(parse_x_handle("https://x.com/i/bookmarks"))
        self.assertIsNone(parse_x_handle("invalid handle!"))
        self.assertIsNone(parse_x_handle("way_too_long_handle_12345"))

    def test_extract_x_profile_handle(self):
        self.assertEqual(extract_x_profile_handle("https://x.com/Ahmedtebib3q"), "Ahmedtebib3q")
        self.assertIsNone(extract_x_profile_handle("https://x.com/Ahmedtebib3q/status/12345"))
        self.assertIsNone(extract_x_profile_handle("https://x.com/explore"))


class TestXFollowVerifier(unittest.TestCase):
    def setUp(self):
        self.session = MagicMock()
        self.verifier = XFollowVerifier(
            auth_token="dummy_auth_token",
            ct0="dummy_ct0_token",
            cache_ttl=30.0,
            negative_cooldown=5.0,
            session=self.session,
        )

    def test_not_configured(self):
        v = XFollowVerifier(auth_token="", ct0="", session=self.session)
        res = v.check_follow("user1", "target1")
        self.assertFalse(res.is_following)
        self.assertEqual(res.status, "not_configured")

    def test_following_true_and_cached(self):
        self.session.get.return_value = _mock_response(
            200, {"relationship": {"source": {"following": True}}}
        )
        res1 = self.verifier.check_follow("@Crypto_list10", "https://x.com/HIMACHART1")
        self.assertTrue(res1.is_following)
        self.assertEqual(res1.status, "ok")
        self.assertFalse(res1.cached)

        res2 = self.verifier.check_follow("Crypto_list10", "HIMACHART1")
        self.assertTrue(res2.is_following)
        self.assertTrue(res2.cached)
        self.assertEqual(self.session.get.call_count, 1)

    def test_not_following_false(self):
        self.session.get.return_value = _mock_response(
            200, {"relationship": {"source": {"following": False}}}
        )
        res = self.verifier.check_follow("user_a", "target_b")
        self.assertFalse(res.is_following)
        self.assertEqual(res.status, "not_following")

    def test_target_not_found_404(self):
        self.session.get.return_value = _mock_response(404, {"errors": [{"code": 50}]})
        res = self.verifier.check_follow("user_a", "missing_user")
        self.assertFalse(res.is_following)
        self.assertEqual(res.status, "target_not_found")

    def test_source_not_found_403_code_163(self):
        self.session.get.return_value = _mock_response(403, {"errors": [{"code": 163}]})
        res = self.verifier.check_follow("ghost_src", "target_b")
        self.assertFalse(res.is_following)
        self.assertEqual(res.status, "not_following")

    def test_rate_limit_429_falls_back_to_followers_list(self):
        self.session.get.side_effect = [
            _mock_response(429, {}),
            _mock_response(200, {"users": [{"screen_name": "FreshFollower"}]}),
        ]
        res = self.verifier.check_follow("freshfollower", "target_b")
        self.assertTrue(res.is_following)
        self.assertEqual(res.status, "ok")
        self.assertEqual(self.session.get.call_count, 2)


if __name__ == "__main__":
    unittest.main()
