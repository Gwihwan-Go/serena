"""Per-call LSP deadline; does not mutate a shared server's default timeout."""
from contextlib import contextmanager
from contextvars import ContextVar
import math
import time

_deadline = ContextVar('lsp_request_deadline', default=None)


@contextmanager
def request_budget(seconds):
    seconds = float(seconds)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError('request budget must be finite and positive')
    prior = _deadline.get()
    deadline = time.monotonic() + seconds
    token = _deadline.set(min(prior, deadline) if prior is not None else deadline)
    try:
        yield
    finally:
        _deadline.reset(token)


def remaining_timeout(default=None):
    deadline = _deadline.get()
    if deadline is None:
        return default
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError('LSP operation deadline exhausted')
    return min(default, remaining) if default is not None else remaining
