"""Opt-in wall-clock timings for one in-process /ask request."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter_ns

_sample: ContextVar[dict[str, int] | None] = ContextVar("week4_timing_sample", default=None)


@contextmanager
def capture() -> Iterator[dict[str, int]]:
    """Collect elapsed nanoseconds across the ASGI request and its sync workers."""
    sample: dict[str, int] = {}
    token = _sample.set(sample)
    try:
        yield sample
    finally:
        _sample.reset(token)


@contextmanager
def measure(stage: str) -> Iterator[None]:
    sample = _sample.get()
    if sample is None:
        yield
        return
    started = perf_counter_ns()
    try:
        yield
    finally:
        sample[stage] = sample.get(stage, 0) + perf_counter_ns() - started
