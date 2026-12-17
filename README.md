<div align="center">

# x-follow-verifier

**Lightweight Python toolkit to verify if an X (Twitter) user follows a target account — without paid X API tiers or GraphQL transaction IDs.**

[![CI](https://github.com/houaidjihoussem-cmyk/x-follow-verifier/actions/workflows/ci.yml/badge.svg)](https://github.com/houaidjihoussem-cmyk/x-follow-verifier/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

</div>

---

## Why This Exists

Paid X API tiers make simple follow-verification expensive for indie developers, Telegram quest bots, and community gates. On the other hand, scanning recent followers lists fails whenever a target account has thousands of followers and the user followed earlier.

`x-follow-verifier` solves both problems cleanly:

1. **Direct Relationship Check (`1.1/friendships/show.json`):** Verifies `source -> target` in **1 lightweight request**, working for both brand-new and long-time followers even on accounts with 10,000+ followers.
2. **Automatic Fallback (`1.1/followers/list.json`):** Falls back to the recent 200 followers feed if `friendships/show` hits a rate limit.
3. **Zero Paid API Keys & Zero GraphQL Hashes:** Uses only a standard web session (`auth_token` + `ct0` from a dedicated checker account) — no `x-client-transaction-id` or rotating GraphQL `queryId` needed.
4. **Thread-Safe TTL Caching:** Caches positive checks (30s) and negative cooldowns (5s) out of the box to protect your checker session.

---

## Quick Start

### 1. Install

```bash
git clone https://github.com/houaidjihoussem-cmyk/x-follow-verifier.git
cd x-follow-verifier
pip install -r requirements.txt
```

### 2. Configure Session Cookies

Copy `.env.example` to `.env` and add `auth_token` and `ct0` from a **dedicated secondary X account**:

```env
X_AUTH_TOKEN="your_secondary_x_auth_token"
X_CT0="your_secondary_x_ct0"
```

> **Note:** Use a dedicated secondary X account rather than your personal/brand account. You only need one checker session to verify followers of **any public X account**.

### 3. Python Usage

```python
from dotenv import load_dotenv
from x_follow_verifier import XFollowVerifier

load_dotenv()

verifier = XFollowVerifier()
result = verifier.check_follow("@follower_handle", "@target_account")

print(result.is_following)  # True or False
print(result.status)        # "ok", "not_following", "target_not_found", ...
```

### 4. CLI Usage

```bash
python cli.py --follower @follower_handle --target @target_account
python cli.py -f https://x.com/follower_handle -t @target_account --json
```

### 5. Telegram Bot Example

See [examples/telegram_bot.py](examples/telegram_bot.py) for a complete `pyTelegramBotAPI` integration.

---

## Status Codes

| Status | Meaning |
| :--- | :--- |
| `ok` | `follower` follows `target` |
| `not_following` | `follower` does not follow `target` (or source handle does not exist) |
| `target_not_found` | Target X account does not exist (`404`) |
| `invalid_handle` | Input handle or URL failed format validation |
| `not_configured` | `X_AUTH_TOKEN` or `X_CT0` missing |
| `auth_expired` | Checker session expired or rejected (`401`/`403`) |
| `rate_limited` | X rate limit hit (`429`) |

---

## Run Tests

```bash
python -m unittest discover -s tests -v
```

---

## Disclaimer

This project is provided for educational and community-verification purposes. Respect X's rate limits and terms of service, keep TTL caching enabled, and never commit real `.env` credentials.

---

## Author

**Ahmed Tebib** — [tebibahmed31@gmail.com](mailto:tebibahmed31@gmail.com) • [@houaidjihoussem-cmyk](https://github.com/houaidjihoussem-cmyk)
