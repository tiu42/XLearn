"""Failed-login counter per email in Redis (D-18, NFR-SEC-01).

Key ``login_fail:{email}``. The first failure opens a window of ``lock_seconds``;
reaching ``max_failures`` inside it locks the email for a full ``lock_seconds``.
Counting by email (not by user) works the same for emails that match no account,
so the lock reveals nothing (UC-01 2a).
"""

from redis.asyncio import Redis


def _key(email: str) -> str:
    return f"login_fail:{email.strip().lower()}"


async def seconds_locked(redis: Redis, email: str, *, max_failures: int) -> int:
    """Seconds left on the lock; 0 when the email may try to log in."""
    key = _key(email)
    count = await redis.get(key)
    if count is None or int(count) < max_failures:
        return 0
    ttl = int(await redis.ttl(key))
    return max(ttl, 1)


async def record_failure(redis: Redis, email: str, *, max_failures: int, lock_seconds: int) -> int:
    """Count a failure; returns the new count."""
    key = _key(email)
    count = int(await redis.incr(key))
    if count == 1 or count >= max_failures:
        await redis.expire(key, lock_seconds)
    return count


async def reset(redis: Redis, email: str) -> None:
    await redis.delete(_key(email))
