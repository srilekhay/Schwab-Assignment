"""
Short code generation.

Approach: hash the long URL + a monotonically increasing salt with MD5,
base62-encode the first few bytes. This keeps codes short (6-7 chars),
deterministic-ish, and collision-checked against the DB before saving.

A production system would more likely use a distributed ID generator
(e.g. a Snowflake-style ID or a DB sequence) to avoid any collision
checking at all under high write concurrency. See ARCHITECTURE.md.
"""
import hashlib
import string

ALPHABET = string.digits + string.ascii_lowercase + string.ascii_uppercase
BASE = len(ALPHABET)


def _base62_encode(num: int) -> str:
    if num == 0:
        return ALPHABET[0]
    chars = []
    while num > 0:
        num, rem = divmod(num, BASE)
        chars.append(ALPHABET[rem])
    return "".join(reversed(chars))


def generate_short_code(long_url: str, salt: int = 0, length: int = 7) -> str:
    digest = hashlib.md5(f"{long_url}:{salt}".encode()).hexdigest()
    num = int(digest[:12], 16)
    code = _base62_encode(num)
    return code[:length]


def generate_unique_short_code(long_url: str, exists_fn, max_attempts: int = 20) -> str:
    """
    Keeps generating candidate codes (bumping the salt) until one that
    isn't already taken is found. exists_fn(code) -> bool is injected so
    this function has no direct DB dependency and is easy to unit test.
    """
    for salt in range(max_attempts):
        code = generate_short_code(long_url, salt=salt)
        if not exists_fn(code):
            return code
    raise RuntimeError("Could not generate a unique short code after max attempts")
