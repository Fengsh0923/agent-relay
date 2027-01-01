import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .contracts import FORMATS, ContractError, validate_output
from .receipts import ReceiptStore
from .runner import Policy, ProviderError, run_task


def demo():
    def busy(prompt, *, timeout):
        raise ProviderError("quota")

    def backup(prompt, *, timeout):
        return '{"report":"ready"}'

    def lost(key, body):
        raise TimeoutError()

    result = run_task(
        Policy("primary", ("backup",), contract="json"),
        "daily summary",
        {"primary": busy, "backup": backup},
    )
    invalid = run_task(
        Policy("backup", contract="json"), "example", {"backup": lambda *a, **kw: "["}
    )
    sent = []

    def deliver(key, body):
        sent.append(key)
        return True

    with TemporaryDirectory() as folder:
        store = ReceiptStore(Path(folder) / "demo.sqlite")
        first = store.commit("daily", result.output, deliver)
        duplicate = store.commit("daily", result.output, deliver)
        unknown = store.commit("other", result.output, lost)
        again = store.commit("other", result.output, deliver)
    return {
        "generation": result.summary(),
        "bad_json": invalid.failure,
        "delivery": [first, duplicate],
        "simulated_deliveries": len(sent),
        "lost_ack": [unknown, again],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Offline task policy demo and output checks")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("demo", help="run a synthetic fallback and local delivery")
    check = commands.add_parser("check", help="validate stdin without echoing it")
    check.add_argument("--format", choices=FORMATS, default="text")
    check.add_argument("--min-chars", type=int, default=1)
    check.add_argument("--reject-placeholders", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "demo":
        print(json.dumps(demo(), indent=2))
        return 0
    try:
        validate_output(
            sys.stdin.read(),
            args.format,
            min_chars=args.min_chars,
            forbid_placeholders=args.reject_placeholders,
        )
    except ContractError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print("valid")
    return 0
