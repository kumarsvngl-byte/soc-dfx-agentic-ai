"""Reusable stimulus sequences (directed patterns + randomized helpers)."""
import os
import random
import zlib

DIRECTED_PATTERNS = [0x00, 0xFF, 0x55, 0xAA, 0xA5, 0x3C, 0x01, 0x80]


def seeded_rng(test_name):
    """Deterministic per-test RNG; override the stream with SEED=<n>."""
    seed = int(os.environ.get("SEED", "42"))
    return random.Random(seed * 1000003 + zlib.crc32(test_name.encode()))


def random_bytes(rng, count):
    return [rng.randrange(256) for _ in range(count)]


async def uart_send_ascii(env, text):
    if isinstance(text, str):
        text = text.encode()
    await env.uart.send_bytes(list(text))
