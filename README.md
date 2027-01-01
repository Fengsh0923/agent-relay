# Agent Relay

[简体中文](README.zh-CN.md) · Python 3.11+ · MIT · Release candidate

A morning report can fail twice. The first model runs out of quota. The backup writes the report, but the delivery service times out before confirming receipt. Retrying generation and retrying delivery have different consequences.

Agent Relay separates those decisions. Bring your own Python adapters. The core uses the standard library and the local demo needs no accounts.

## Try it from a checkout

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
agent-relay demo
printf '%s\n' '{"ready":true}' | agent-relay check --format json
python examples/quickstart.py
```

For an offline install, replace the install line with `python -m pip install --no-index --no-deps /path/to/agent_relay_local-0.1.0rc1-py3-none-any.whl`. Building from source requires Hatchling.

The demo uses two synthetic providers and a temporary receipt database. Expect two generation attempts, one simulated delivery, and two `ambiguous` results after a lost acknowledgement.

## Use your own provider

```python
from agent_relay import Policy, ProviderError, run_task


def first(prompt, *, timeout):
    raise ProviderError("quota")


def second(prompt, *, timeout):
    return '{"summary":"Demo complete"}'


result = run_task(
    Policy("first", fallbacks=("second",), contract="json"),
    "Write a short report",
    {"first": first, "second": second},
)
print(result.summary())
```

Replace the functions with trusted callables. A provider must return a string, enforce the supplied timeout in seconds and map known failures to `ProviderError`. Keep side effects out of generation. The synchronous runner cannot interrupt a blocked adapter.

| Signal | Decision |
| --- | --- |
| timeout, transport, rate_limit | Retry up to the configured attempts per provider, then try the next one |
| quota, unavailable | Advance immediately if another provider was configured |
| auth, rejected, invalid output, unknown exception | Stop |

The default is one attempt and no fallback. Configure `attempts_per_provider`, a fixed `retry_delay` in seconds and an ordered tuple of `fallbacks`. Every fallback receives the original prompt. Check its data policy first. Missing adapters fail before generation.

Use `result.status == "success"` before consuming `result.output`. The summary excludes prompts and generated text. Raw output stays in memory. JSON requires an object, NDJSON an object per nonblank line. Text and Markdown support an optional placeholder check. These checks cannot verify factual accuracy.

## Deliver once per local key

```python
from agent_relay import ReceiptStore


def deliver(key, body):
    # Simulate an explicit acknowledgement. A real sender must verify its response.
    print("Delivered", key)
    return True


store = ReceiptStore("receipts.sqlite")
print(store.commit("demo:2027-01-01", "same body", deliver))
```

Use a stable key per intended effect, including destination and period. Reuse the same private database across invocations. A SQLite claim is committed before the callback runs. Only a literal True acknowledges receipt.

| Status | Action |
| --- | --- |
| committed | Delivery was acknowledged earlier or just now. The same key and body will not send again |
| conflict | The key has another body. Investigate the mismatch |
| pending | A sender may be running or may have stopped mid-delivery. Check the recipient |
| ambiguous | Delivery was attempted without a reliable acknowledgement. Reconcile before acting |

There is no automatic reclaim. A crash after the claim can leave an unsent item pending. Consult the receiver using the same key and reconcile manually. Do not blindly delete the database or rotate keys. Use downstream idempotency where available. Separate databases, lost state and independent hosts cannot guarantee exactly-once delivery.

## Scope and development

The CLI validates standard input with `check --format text|markdown|json|ndjson`, `--min-chars N` and `--reject-placeholders`. A valid payload exits 0, invalid data exits 1. The CLI has no live model or delivery credentials. The Python API is the integration point.

See [the runnable example](examples/quickstart.py), [test instructions](CONTRIBUTING.md), [security notes](SECURITY.md) and [license](LICENSE).
