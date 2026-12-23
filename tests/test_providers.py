import io
import json
import unittest
import urllib.error

from si_mind import providers

PAYLOAD = {"choices": [{"message": {"content": "ok"}}]}


class FakeResponse:
    def __init__(self, payload: bytes):
        self.payload = payload

    def read(self, *args):
        return self.payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://example.test", code, "err", None, io.BytesIO(b"body"))


def opener_from(outcomes):
    calls = []

    def opener(request, timeout=None):
        calls.append(timeout)
        item = outcomes.pop(0)
        if isinstance(item, Exception):
            raise item
        return FakeResponse(item)

    return opener, calls


class RetryTests(unittest.TestCase):
    def _post(self, outcomes, attempts=3):
        opener, calls = opener_from(list(outcomes))
        waits: list[float] = []
        result = providers._post_json(
            "https://example.test",
            {},
            {"x": 1},
            1,
            "test",
            opener=opener,
            sleeper=waits.append,
            attempts=attempts,
        )
        return result, calls, waits

    def test_retryable_status_then_success(self):
        result, calls, waits = self._post([http_error(503), json.dumps(PAYLOAD).encode()])
        self.assertEqual(result, PAYLOAD)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(waits), 1)

    def test_client_error_is_not_retried(self):
        with self.assertRaises(providers.ProviderError) as caught:
            self._post([http_error(401), json.dumps(PAYLOAD).encode()])
        self.assertIn("401", caught.exception.detail or "")

    def test_retries_are_capped(self):
        opener, calls = opener_from([http_error(503), http_error(503), http_error(503)])
        with self.assertRaises(providers.ProviderError):
            providers._post_json(
                "https://example.test", {}, {}, 1, "test", opener=opener, sleeper=lambda _: None, attempts=3
            )
        self.assertEqual(len(calls), 3)

    def test_network_error_is_retried(self):
        result, calls, _ = self._post(
            [urllib.error.URLError("down"), json.dumps(PAYLOAD).encode()]
        )
        self.assertEqual(result, PAYLOAD)
        self.assertEqual(len(calls), 2)

    def test_unparseable_body_raises(self):
        with self.assertRaises(providers.ProviderError):
            self._post([b"not json"])


if __name__ == "__main__":
    unittest.main()
