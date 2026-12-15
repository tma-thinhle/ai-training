"""A simulated Jira outage for the demo menu."""

import time

import httpx

def timeout_transport(request: httpx.Request) -> httpx.Response:
    # Simulate a short wait so the demo can show reads and retries as they happen.
    time.sleep(0.45)
    raise httpx.ReadTimeout("Simulated Jira timeout.", request=request)


def report_retry(on_activity, failed_attempt: int):
    if on_activity is not None:
        on_activity({"type": "progress", "stage": "retry", "failed_attempt": failed_attempt})
