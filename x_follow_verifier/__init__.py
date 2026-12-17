"""x_follow_verifier - Lightweight X (Twitter) follow verification toolkit."""

from x_follow_verifier.verifier import (
    FollowCheckResult,
    XFollowVerifier,
    extract_x_profile_handle,
    parse_x_handle,
)

__all__ = [
    "FollowCheckResult",
    "XFollowVerifier",
    "extract_x_profile_handle",
    "parse_x_handle",
]
__version__ = "1.0.0"
