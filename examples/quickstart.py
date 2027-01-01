"""No credentials, external services or third-party dependencies."""

from pathlib import Path
from tempfile import TemporaryDirectory

from agent_relay import Policy, ProviderError, ReceiptStore, run_task


def primary(prompt, *, timeout):
    raise ProviderError("quota")


def standby(prompt, *, timeout):
    return '{"demo":"Morning brief ready"}'


def deliver(key, body):
    # Replace with your transport. Only return True on explicit acknowledgement.
    print("Simulated delivery", key)
    return True


policy = Policy("primary", fallbacks=("standby",), contract="json")
result = run_task(policy, "Draft the morning brief", {"primary": primary, "standby": standby})
print(result.summary())
if result.status != "success":
    raise SystemExit(1)
with TemporaryDirectory() as demo:
    receipts = ReceiptStore(Path(demo) / "receipts.sqlite")
    for _ in range(2):
        print(receipts.commit("brief:sample-day", result.output, deliver))
