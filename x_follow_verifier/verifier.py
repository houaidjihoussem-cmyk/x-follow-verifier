"""Core X (Twitter) follow verification client using session endpoints."""

from __future__ import annotations

import logging
import os
import re
import threading
import time
import urllib.parse
from dataclasses import dataclass

import requests

# Public X web client bearer token (shared static client token)
X_WEB_BEARER = (
    "Bearer AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs"
    "%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA"
)
FRIENDSHIP_SHOW_URL = "https://x.com/i/api/1.1/friendships/show.json"
FOLLOWERS_LIST_URL = "https://x.com/i/api/1.1/followers/list.json"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
)

_HANDLE_RE = re.compile(r"^[A-Za-z0-9_]{1,15}$")
_RESERVED_PATHS = {
    "i", "home", "explore", "search", "notifications", "messages",
    "settings", "compose", "intent", "hashtag", "login", "signup", "tos", "privacy",
}


@dataclass(frozen=True)
class FollowCheckResult:
    """Structured result returned by XFollowVerifier.check_follow()."""

    is_following: bool
    status: str  # "ok", "not_following", "target_not_found", "invalid_handle", "not_configured", "rate_limited", "auth_expired", "error"
    follower: str = ""
    target: str = ""
    cached: bool = False


def parse_x_handle(raw: str) -> str | None:
    """Extract and validate an X handle from a @username, plain handle, or profile URL."""
    val = str(raw or "").strip()
    if not val:
        return None
    low = val.lower()
    if "x.com/" in low or "twitter.com/" in low:
        if not low.startswith(("http://", "https://")):
            val = "https://" + val
        parsed = urllib.parse.urlparse(val)
        parts = [p for p in parsed.path.split("/") if p]
        if not parts:
            return None
        val = parts[0]
    val = val.lstrip("@").strip()
    if val.lower() in _RESERVED_PATHS or not _HANDLE_RE.match(val):
        return None
    return val


def extract_x_profile_handle(url_or_handle: str) -> str | None:
    """Extract a profile handle only when input points to a user profile (not /status/ etc.)."""
    raw = str(url_or_handle or "").strip()
    if not raw:
        return None
    low = raw.lower()
    if "x.com/" in low or "twitter.com/" in low:
        if not low.startswith(("http://", "https://")):
            raw = "https://" + raw
        parsed = urllib.parse.urlparse(raw)
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) != 1:
            return None
        candidate = parts[0].lstrip("@")
        if candidate.lower() in _RESERVED_PATHS or not _HANDLE_RE.match(candidate):
            return None
        return candidate
    candidate = raw.lstrip("@")
    if candidate.lower() in _RESERVED_PATHS or not _HANDLE_RE.match(candidate):
        return None
    return candidate


class XFollowVerifier:
    """
    Verifies whether one X account follows another without paid X API tiers
    and without computing GraphQL transaction IDs.

    Primary check uses `1.1/friendships/show.json` (checks both new and historical
    followers regardless of follower count). Falls back to `1.1/followers/list.json`
    if rate-limited.
    """

    def __init__(
        self,
        auth_token: str | None = None,
        ct0: str | None = None,
        *,
        cache_ttl: float = 30.0,
        negative_cooldown: float = 5.0,
        timeout: float = 10.0,
        user_agent: str = DEFAULT_USER_AGENT,
        session: requests.Session | None = None,
    ) -> None:
        self.auth_token = (auth_token if auth_token is not None else os.getenv("X_AUTH_TOKEN", "")).strip()
        self.ct0 = (ct0 if ct0 is not None else os.getenv("X_CT0", "")).strip()
        self.cache_ttl = float(cache_ttl)
        self.negative_cooldown = float(negative_cooldown)
        self.timeout = float(timeout)
        self.user_agent = user_agent
        self._http = session or requests.Session()
        self._lock = threading.Lock()
        self._pair_cache: dict[tuple[str, str], tuple[float, bool]] = {}
        self._followers_cache: dict[str, tuple[float, set[str]]] = {}

    @property
    def is_configured(self) -> bool:
        """Return True if both auth_token and ct0 cookies are set."""
        return bool(self.auth_token and self.ct0)

    def _headers(self) -> dict[str, str]:
        return {
            "authorization": X_WEB_BEARER,
            "x-csrf-token": self.ct0,
            "x-twitter-auth-type": "OAuth2Session",
            "x-twitter-active-user": "yes",
            "user-agent": self.user_agent,
        }

    def _cookies(self) -> dict[str, str]:
        return {"auth_token": self.auth_token, "ct0": self.ct0}

    def _query_friendship(self, follower: str, target: str) -> tuple[bool | None, str]:
        try:
            resp = self._http.get(
                FRIENDSHIP_SHOW_URL,
                params={"source_screen_name": follower, "target_screen_name": target},
                headers=self._headers(),
                cookies=self._cookies(),
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            logging.warning("X friendships/show network error: %s", exc)
            return None, "error"

        if resp.status_code == 200:
            try:
                following = resp.json().get("relationship", {}).get("source", {}).get("following")
                if following is True:
                    return True, "ok"
                if following is False:
                    return False, "not_following"
                return None, "error"
            except ValueError:
                return None, "error"

        if resp.status_code == 404:
            return False, "target_not_found"
        if resp.status_code == 403:
            try:
                errs = resp.json().get("errors") or []
                if any(e.get("code") == 163 for e in errs):
                    return False, "not_following"
            except ValueError:
                pass
            return None, "auth_expired"
        if resp.status_code == 401:
            return None, "auth_expired"
        if resp.status_code == 429:
            return None, "rate_limited"
        return None, "error"

    def _fetch_recent_followers(self, target: str, count: int = 200) -> tuple[set[str] | None, str]:
        try:
            resp = self._http.get(
                FOLLOWERS_LIST_URL,
                params={
                    "screen_name": target,
                    "count": str(max(20, min(200, int(count)))),
                    "skip_status": "true",
                },
                headers=self._headers(),
                cookies=self._cookies(),
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            logging.warning("X followers/list network error: %s", exc)
            return None, "error"

        if resp.status_code == 200:
            try:
                users = resp.json().get("users") or []
                return {
                    str(u.get("screen_name")).strip().lower()
                    for u in users
                    if u.get("screen_name")
                }, "ok"
            except ValueError:
                return None, "error"

        if resp.status_code == 404:
            return None, "target_not_found"
        if resp.status_code in (401, 403):
            return None, "auth_expired"
        if resp.status_code == 429:
            return None, "rate_limited"
        return None, "error"

    def check_follow(self, follower_handle: str, target_handle: str) -> FollowCheckResult:
        """Check whether `follower_handle` follows `target_handle`."""
        clean_follower = parse_x_handle(follower_handle)
        clean_target = parse_x_handle(target_handle)
        if not clean_follower or not clean_target:
            return FollowCheckResult(False, "invalid_handle", follower_handle, target_handle)

        if not self.is_configured:
            return FollowCheckResult(False, "not_configured", clean_follower, clean_target)

        f_low = clean_follower.lower()
        t_low = clean_target.lower()
        now = time.time()

        with self._lock:
            pair = self._pair_cache.get((f_low, t_low))
            if pair:
                ts, is_foll = pair
                if is_foll and (now - ts) <= self.cache_ttl:
                    return FollowCheckResult(True, "ok", clean_follower, clean_target, cached=True)
                if not is_foll and (now - ts) < self.negative_cooldown:
                    return FollowCheckResult(False, "not_following", clean_follower, clean_target, cached=True)

        direct_ok, direct_status = self._query_friendship(clean_follower, clean_target)
        if direct_ok is True:
            with self._lock:
                self._pair_cache[(f_low, t_low)] = (time.time(), True)
            return FollowCheckResult(True, "ok", clean_follower, clean_target)

        if direct_status in ("not_following", "target_not_found", "auth_expired"):
            if direct_status == "not_following":
                with self._lock:
                    if len(self._pair_cache) > 5000:
                        self._pair_cache = {
                            k: v for k, v in self._pair_cache.items()
                            if (now - v[0]) <= self.cache_ttl
                        }
                    self._pair_cache[(f_low, t_low)] = (time.time(), False)
            return FollowCheckResult(False, direct_status, clean_follower, clean_target)

        # Fallback: check recent 200 followers if friendships/show hit rate limit/transient issue
        with self._lock:
            cached = self._followers_cache.get(t_low)
            if cached:
                fetched_ts, cached_set = cached
                if f_low in cached_set and (now - fetched_ts) <= self.cache_ttl:
                    return FollowCheckResult(True, "ok", clean_follower, clean_target, cached=True)
                if (now - fetched_ts) < self.negative_cooldown:
                    return FollowCheckResult(False, "not_following", clean_follower, clean_target, cached=True)

        handles, list_status = self._fetch_recent_followers(clean_target, count=200)
        if handles is None:
            err_status = direct_status if direct_status == "rate_limited" else list_status
            return FollowCheckResult(False, err_status, clean_follower, clean_target)

        now_after = time.time()
        is_member = f_low in handles
        with self._lock:
            if len(self._followers_cache) > 500:
                self._followers_cache = {
                    k: v for k, v in self._followers_cache.items()
                    if (now_after - v[0]) <= self.cache_ttl
                }
            self._followers_cache[t_low] = (now_after, handles)
            self._pair_cache[(f_low, t_low)] = (now_after, is_member)

        if is_member:
            return FollowCheckResult(True, "ok", clean_follower, clean_target)
        return FollowCheckResult(False, "not_following", clean_follower, clean_target)
