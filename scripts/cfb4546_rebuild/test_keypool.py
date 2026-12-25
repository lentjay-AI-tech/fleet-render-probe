import unittest

from keypool import AllKeysUnavailable, KeyPool


class FakeHTTPError(Exception):
    def __init__(self, code, retry_after=None):
        super().__init__(f"HTTP Error {code}")
        self.code = code
        self.headers = {"Retry-After": str(retry_after)} if retry_after else {}


class KeyPoolTest(unittest.TestCase):
    def make(self, keys=("a", "b", "c")):
        self.now = [1000.0]
        self.logs = []
        return KeyPool(list(keys), clock=lambda: self.now[0],
                       rng=lambda: 0.0, log=self.logs.append)

    def test_dedupe_and_empty(self):
        pool = self.make(["a", "a", "", "b", "a"])
        self.assertEqual(pool.keys, ["a", "b"])

    def test_least_used_first(self):
        pool = self.make()
        seen = [pool.acquire()[0] for _ in range(6)]
        self.assertEqual(seen, [0, 1, 2, 0, 1, 2])
        self.assertEqual(pool.attempts, [2, 2, 2])

    def test_429_rotates_immediately_to_least_used(self):
        pool = self.make()
        calls = []

        def fn(i, k):
            calls.append(i)
            if i == 0:
                raise FakeHTTPError(429)
            return i

        self.assertEqual(pool.run(fn), 1)
        self.assertEqual(calls, [0, 1])
        # cooling key skipped until cooldown expires
        self.assertEqual(pool.acquire()[0], 2)
        self.now[0] += 91
        self.assertEqual(pool.acquire()[0], 0)  # least attempts again

    def test_retry_after_wins_over_backoff(self):
        pool = self.make(["a", "b"])
        pool.report_failure(0, 429, retry_after_s=300)
        self.assertEqual(pool.cooldown_until[0], 1300.0)

    def test_dead_codes_never_reused(self):
        pool = self.make()
        for code in (400, 401, 402, 403):
            p = self.make()
            p.report_failure(0, code)
            self.assertIn(0, p.dead)
            self.assertNotEqual(p.acquire()[0], 0)
        pool.report_failure(0, 403)
        pool.report_failure(1, 400)
        pool.report_failure(2, 401)
        with self.assertRaises(AllKeysUnavailable):
            pool.acquire()

    def test_all_cooling_fails_closed_no_hammer(self):
        pool = self.make(["a", "b"])
        calls = []

        def fn(i, k):
            calls.append(i)
            raise FakeHTTPError(429)

        with self.assertRaises(AllKeysUnavailable):
            pool.run(fn)
        self.assertEqual(calls, [0, 1])  # each key once, no retry storm

    def test_assertion_propagates_not_a_key_failure(self):
        pool = self.make()
        with self.assertRaises(AssertionError):
            pool.run(lambda i, k: (_ for _ in ()).throw(AssertionError("gate no")))
        self.assertEqual(pool.dead, set())
        self.assertEqual(pool.cooldown_until, [0.0, 0.0, 0.0])

    def test_logs_indices_only_never_key_material(self):
        pool = self.make(["SECRETKEYONE", "SECRETKEYTWO"])
        pool.report_failure(0, 429)
        pool.report_failure(1, 403)
        self.assertTrue(self.logs)
        for line in self.logs:
            self.assertNotIn("SECRETKEY", line)
            self.assertIn("idx=", line)


if __name__ == "__main__":
    unittest.main()
