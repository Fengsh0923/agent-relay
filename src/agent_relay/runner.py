"""Pure generation. Keep irreversible operations in a separate delivery step."""

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from math import isfinite
from typing import Protocol

from .contracts import FORMATS, ContractError, validate_output

_TRANSIENT = {"timeout", "transport", "rate_limit"}
_SWITCH_ONLY = {"quota", "unavailable"}
_CODES = _TRANSIENT | _SWITCH_ONLY | {"auth", "rejected"}


class Provider(Protocol):
    def __call__(self, prompt: str, *, timeout: float) -> str: ...


class ProviderError(Exception):
    """Adapters map failures to a documented category without passing response bodies."""

    def __init__(self, code: str):
        if code not in _CODES:
            raise ValueError("unknown provider failure")
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class Policy:
    primary: str
    fallbacks: tuple[str, ...] = ()
    attempts_per_provider: int = 1
    timeout: float = 60
    retry_delay: float = 1
    contract: str = "text"
    min_chars: int = 1
    forbid_placeholders: bool = False

    def __post_init__(self):
        if not isinstance(self.fallbacks, tuple):
            raise ValueError("pass a tuple of fallback names")
        names = (self.primary, *self.fallbacks)
        if not all(isinstance(n, str) and n.strip() for n in names) or len(names) != len(
            set(names)
        ):
            raise ValueError("provider names must be nonempty and unique")
        if self.contract not in FORMATS:
            raise ValueError("invalid contract")
        for n in (self.attempts_per_provider, self.min_chars):
            if type(n) is not int or n < 1:
                raise ValueError("positive integer required")
        for n in (self.timeout, self.retry_delay):
            if type(n) not in (int, float) or not isfinite(n) or n < 0:
                raise ValueError("invalid duration")
        if self.timeout == 0:
            raise ValueError("timeout must be positive")


@dataclass(frozen=True)
class RunResult:
    status: str
    provider: str
    attempts: int
    failure: str | None = None
    output: str | None = field(default=None, repr=False)

    def summary(self) -> dict:
        """Explicitly allowlist the fields intended for logs."""
        return dict(
            status=self.status,
            provider=self.provider,
            attempts=self.attempts,
            failure=self.failure,
        )


def run_task(
    policy: Policy,
    prompt: str,
    providers: Mapping[str, Provider],
    *,
    sleep: Callable[[float], None] = time.sleep,
) -> RunResult:
    """Only configured fallbacks receive the prompt. Provider adapters enforce timeout."""
    chain = (policy.primary, *policy.fallbacks)
    if not isinstance(prompt, str):
        raise TypeError("prompt must be text")
    if any(not callable(providers.get(name)) for name in chain):
        raise ValueError("every configured provider needs an adapter")
    attempts = 0
    for name in chain:
        for trial in range(policy.attempts_per_provider):
            if trial:
                sleep(policy.retry_delay)
            attempts += 1
            try:
                output = providers[name](prompt, timeout=policy.timeout)
            except ProviderError as exc:
                failure = exc.code
            except TimeoutError:
                failure = "timeout"
            except ConnectionError:
                failure = "transport"
            except Exception:
                return RunResult("failed", name, attempts, "adapter_error")
            else:
                try:
                    validate_output(
                        output,
                        policy.contract,
                        min_chars=policy.min_chars,
                        forbid_placeholders=policy.forbid_placeholders,
                    )
                except ContractError:
                    return RunResult("failed", name, attempts, "contract")
                return RunResult("success", name, attempts, output=output)
            if failure in _SWITCH_ONLY:
                break
            if failure not in _TRANSIENT:
                return RunResult("failed", name, attempts, failure)
    return RunResult("failed", name, attempts, failure)
