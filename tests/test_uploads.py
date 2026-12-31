import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import uploads


class FakeError(Exception):
    def __init__(self, msg, status=None, content=b""):
        super().__init__(msg)
        self.content = content
        self.resp = type("R", (), {"status": status})()


class TestClassify(unittest.TestCase):
    def test_quota(self):
        e = FakeError("403", 403, b'{"reason":"quotaExceeded"}')
        self.assertEqual(uploads.classify_error(e), "quota")

    def test_upload_limit(self):
        e = FakeError("uploadLimitExceeded", 400)
        self.assertEqual(uploads.classify_error(e), "upload_limit")

    def test_forbidden(self):
        self.assertEqual(uploads.classify_error(FakeError("no", 403)), "forbidden")

    def test_auth(self):
        self.assertEqual(uploads.classify_error(FakeError("invalid_grant")), "auth")

    def test_transient(self):
        self.assertEqual(uploads.classify_error(FakeError("boom", 503)), "transient")

    def test_shorts_fallback_decision(self):
        self.assertTrue(uploads.should_try_shorts("quota"))
        self.assertTrue(uploads.should_try_shorts("upload_limit"))
        self.assertFalse(uploads.should_try_shorts("auth"))

    def test_record_status(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.getcwd()
            os.chdir(d)
            try:
                uploads.record_status("long", "failed", "quota", "x")
                last = uploads.last_status()
                self.assertEqual(last["error_class"], "quota")
                self.assertIn("reset", last["next_step"])
                with open("brain.json", encoding="utf-8") as f:
                    self.assertIn("last_run", json.load(f))
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
