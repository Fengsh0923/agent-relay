import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

from agent_relay import ReceiptStore


class Receipts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"
        self.store = ReceiptStore(self.path)
        self.send = Mock(return_value=True)

    def test_once_across_connections(self):
        self.assertIsNone(self.store.status("daily"))
        self.store.commit("daily", "hello", self.send)
        self.assertEqual(
            ReceiptStore(self.path).commit("daily", "hello", self.send), "committed"
        )
        self.send.assert_called_once()

    def test_independent(self):
        for k in ("a", "b"):
            self.store.commit(k, "x", self.send)
        self.assertEqual(self.send.call_count, 2)

    def test_conflict(self):
        self.store.commit("same", "one", self.send)
        self.assertEqual(self.store.commit("same", "two", self.send), "conflict")
        self.send.assert_called_once()

    def test_unknown(self):
        self.send.side_effect = TimeoutError()
        for _ in range(2):
            self.assertEqual(self.store.commit("retry", "x", self.send), "ambiguous")
        self.send.assert_called_once()

    def test_no_ack(self):
        for i, v in enumerate((None, False, "OK", 1)):
            self.send.return_value = v
            self.assertEqual(self.store.commit(str(i), "x", self.send), "ambiguous")

    def test_interrupted(self):
        self.send.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.store.commit("job", "x", self.send)
        self.assertEqual(ReceiptStore(self.path).commit("job", "x", self.send), "pending")
        self.send.assert_called_once()

    def test_concurrent(self):
        def fire(_):
            return ReceiptStore(self.path).commit("once", "body", self.send)

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(fire, range(24)))
        self.assertTrue(set(results) <= {"pending", "committed"})
        self.assertEqual(self.store.status("once"), "committed")
        self.send.assert_called_once()

    def test_privacy(self):
        self.store.commit("secret-key", "secret-body", self.send)
        self.assertNotIn(b"secret-", self.path.read_bytes())
        self.assertEqual(self.path.stat().st_mode & 0o077, 0)

    def test_no_link(self):
        link = self.path.with_suffix(".link")
        link.symlink_to(self.path)
        self.assertRaises(ValueError, ReceiptStore, link)

    def test_invalid_key(self):
        self.assertRaises(ValueError, self.store.commit, "", "x", self.send)
        self.send.assert_not_called()
