import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch

from agent_relay import ContractError, Policy, ProviderError, run_task, validate_output
from agent_relay.cli import demo, main


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.primary = Mock(return_value="generated")
        self.other = Mock(return_value="backup")
        self.adapters = {"p": self.primary, "b": self.other}
        self.sleep = Mock()

    def task(self, **options):
        policy = Policy("p", ("b",), **options)
        return run_task(policy, "request", self.adapters, sleep=self.sleep)

    def test_no_extra_provider(self):
        self.assertEqual(self.task().output, "generated")
        self.other.assert_not_called()

    def test_timeout_forwarded(self):
        self.task(timeout=7)
        self.primary.assert_called_once_with("request", timeout=7)

    def test_quota(self):
        self.primary.side_effect = ProviderError("quota")
        r = self.task(attempts_per_provider=3)
        self.assertEqual((r.attempts, r.provider, r.output), (2, "b", "backup"))
        self.sleep.assert_not_called()

    def test_unavailable(self):
        self.primary.side_effect = ProviderError("unavailable")
        self.assertEqual(self.task().provider, "b")

    def test_backoff(self):
        self.primary.side_effect = [TimeoutError(), "ok"]
        self.assertEqual(self.task(attempts_per_provider=2, retry_delay=3).output, "ok")
        self.sleep.assert_called_once_with(3)

    def test_exhaust(self):
        self.primary.side_effect = ProviderError("rate_limit")
        self.other.side_effect = ConnectionError()
        result = self.task(attempts_per_provider=2)
        self.assertEqual((result.attempts, result.failure), (4, "transport"))

    def test_auth_stops(self):
        self.primary.side_effect = ProviderError("auth")
        self.assertEqual(self.task().failure, "auth")
        self.other.assert_not_called()

    def test_rejected_stops(self):
        self.primary.side_effect = ProviderError("rejected")
        self.assertEqual(self.task().failure, "rejected")
        self.other.assert_not_called()

    def test_private_error(self):
        self.primary.side_effect = Exception("sensitive")
        r = self.task()
        self.assertEqual(r.failure, "adapter_error")
        self.assertNotIn("sensitive", str(r))
        self.other.assert_not_called()

    def test_no_default_fallback(self):
        self.primary.side_effect = TimeoutError()
        self.assertEqual(run_task(Policy("p"), "x", self.adapters).failure, "timeout")
        self.other.assert_not_called()

    def test_preflight(self):
        with self.assertRaises(ValueError):
            run_task(Policy("p", ("missing",)), "q", self.adapters)
        self.primary.assert_not_called()

    def test_contract_is_terminal(self):
        self.primary.return_value = "[]"
        self.assertEqual(self.task(contract="json").failure, "contract")
        self.other.assert_not_called()

    def test_unknown_category(self):
        self.assertRaises(ValueError, ProviderError, "other")

    def test_policy(self):
        for args in [
            dict(fallbacks=("p",)),
            dict(fallbacks="oops"),
            dict(contract="xml"),
            dict(min_chars=0),
            dict(timeout=0),
            dict(timeout=float("nan")),
            dict(retry_delay=-1),
            dict(attempts_per_provider=False),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                Policy("p", **args)

    def test_summary(self):
        r = self.task()
        self.assertNotIn("generated", repr(r))
        self.assertNotIn("output", r.summary())
        self.assertNotIn("request", str(r.summary()))


class CheckTests(unittest.TestCase):
    def test_no_blank(self):
        for value in [" ", None, 7]:
            self.assertRaises(ContractError, validate_output, value)

    def test_object(self):
        self.assertEqual(validate_output("{}", "json"), "{}")

    def test_nested(self):
        self.assertRaises(ContractError, validate_output, '{"x":NaN}', "json")

    def test_array(self):
        self.assertRaises(ContractError, validate_output, "[]", "json")

    def test_lines(self):
        validate_output("{}\n{}\n", "ndjson")
        self.assertRaises(ContractError, validate_output, "{}\n[]", "ndjson")

    def test_length(self):
        self.assertRaises(ContractError, validate_output, "  A  ", min_chars=2)

    def test_placeholder(self):
        validate_output("TODO")
        self.assertRaises(
            ContractError, validate_output, "TODO", "markdown", forbid_placeholders=True
        )

    def test_cli(self):
        for value, expected in [('{"x":"secret"}', 0), ("secret", 1)]:
            out = io.StringIO()
            with (
                redirect_stdout(out),
                redirect_stderr(out),
                patch("sys.stdin", io.StringIO(value)),
            ):
                self.assertEqual(main(["check", "--format", "json"]), expected)
            self.assertNotIn("secret", out.getvalue())

    def test_demo(self):
        r = demo()
        self.assertEqual(r["simulated_deliveries"], 1)
        self.assertEqual(r["lost_ack"], ["ambiguous"] * 2)
