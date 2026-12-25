"""Shared least-used $0 Gemini key pool (Ep46 loop25).

One pool for TTS, vision grid and gate calls. Fixed key order hammered
key 1 into 429 while fresh keys sat unused; _gate had its own weaker
path. Rules: dedupe, least-attempts first, 400-403 = dead for the run,
429/5xx = cooldown max(Retry-After, exp backoff + jitter) and rotate
immediately to next least-used. All cooling/dead = fail closed, never
hammer. Logs carry key indices only, never key material.
"""
import random
import re
import time

DEAD_CODES = (400, 401, 402, 403)
COOLDOWN_CODES = (429, 500, 502, 503, 504)


class AllKeysUnavailable(Exception):
    """Every key dead or cooling: fail closed, do not hammer."""


def error_code(ex):
    code = getattr(ex, "code", None)
    if code is None:
        m = re.search(r"\b(400|401|402|403|429|500|502|503|504)\b", str(ex))
        code = int(m.group(1)) if m else None
    return code


def retry_after(ex):
    headers = getattr(ex, "headers", None) or getattr(ex, "hdrs", None)
    if headers is not None:
        try:
            v = headers.get("Retry-After")
            if v is not None:
                return float(v)
        except Exception:
            pass
    return None


class KeyPool:
    def __init__(self, keys, clock=time.time, rng=random.random, log=print):
        self.keys = [k for k in dict.fromkeys(keys) if k]  # dedupe, keep order
        self.attempts = [0] * len(self.keys)
        self.fails = [0] * len(self.keys)
        self.dead = set()
        self.cooldown_until = [0.0] * len(self.keys)
        self.clock = clock
        self.rng = rng
        self.log = log

    def acquire(self):
        """(index, key) of least-used live, non-cooling key."""
        now = self.clock()
        live = [i for i in range(len(self.keys))
                if i not in self.dead and self.cooldown_until[i] <= now]
        if not live:
            raise AllKeysUnavailable(
                f"all {len(self.keys)} keys dead/cooling "
                f"(dead={sorted(self.dead)} attempts={self.attempts})")
        i = min(live, key=lambda j: (self.attempts[j], j))
        self.attempts[i] += 1
        return i, self.keys[i]

    def report_failure(self, i, code, retry_after_s=None):
        if code in DEAD_CODES:
            self.dead.add(i)
            self.log(f"keypool idx={i} code={code} dead attempts={self.attempts[i]}")
            return
        self.fails[i] += 1
        backoff = min(90.0, 5.0 * (2 ** (self.fails[i] - 1))) + self.rng() * 2.0
        wait = max(retry_after_s or 0.0, backoff)
        self.cooldown_until[i] = self.clock() + wait
        self.log(f"keypool idx={i} code={code} cooldown={wait:.1f}s "
                 f"attempts={self.attempts[i]}")

    def run(self, fn):
        """fn(index, key) -> result. Rotates on dead/cooldown codes.

        AssertionError (a gate verdict, not a key failure) propagates.
        Raises AllKeysUnavailable when no live key remains.
        """
        last = None
        while True:
            i, k = self.acquire()  # raises AllKeysUnavailable: fail closed
            try:
                return fn(i, k)
            except AssertionError:
                raise
            except Exception as ex:
                last = ex
                self.report_failure(i, error_code(ex), retry_after(ex))
        # unreachable; last kept for debugging parity
        raise AllKeysUnavailable(str(last))  # pragma: no cover
