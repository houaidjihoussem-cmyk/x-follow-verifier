"""Command-line entrypoint for x-follow-verifier."""

import argparse
import json
import sys

from dotenv import load_dotenv

from x_follow_verifier.verifier import XFollowVerifier


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="Verify if an X (Twitter) user follows a target account without paid X API tiers."
    )
    parser.add_argument("--follower", "-f", required=True, help="Follower @username or profile URL")
    parser.add_argument("--target", "-t", required=True, help="Target @username or profile URL")
    parser.add_argument("--json", action="store_true", help="Output result as JSON")
    args = parser.parse_args()

    verifier = XFollowVerifier()
    res = verifier.check_follow(args.follower, args.target)

    if args.json:
        print(json.dumps(res.__dict__, ensure_ascii=False, indent=2))
    else:
        badge = "FOLLOWING" if res.is_following else "NOT FOLLOWING"
        print(f"[{badge}] @{res.follower} -> @{res.target} (status={res.status}, cached={res.cached})")

    return 0 if res.is_following else 1


if __name__ == "__main__":
    sys.exit(main())
