"""A simulated Jira outage for the demo menu."""

import time

import httpx

def timeout_transport(request: httpx.Request) -> httpx.Response:
    # Simulate a short wait so the demo can show reads and retries as they happen.
    time.sleep(0.45)
    raise httpx.ReadTimeout("Simulated Jira timeout.", request=request)


def report_retry(on_activity, failed_attempt: int, delay: float, reason: str):
    if on_activity is not None:
        on_activity({"type": "progress", "stage": "retry", "failed_attempt": failed_attempt,
                     "delay_seconds": delay, "reason": reason})


class DemoTransport(httpx.HTTPTransport):
    def __init__(self, scenario: str):
        super().__init__(trust_env=False)
        self.scenario = scenario
        self.first_request = True

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        first_request = self.first_request
        self.first_request = False
        if self.scenario == "rate-limit" and first_request:
            return httpx.Response(429, headers={"Retry-After": "1"})
        should_timeout = (self.scenario == "retry" and first_request) or (
            self.scenario == "partial" and request.url.path == "/issues/ALPHA-2004")
        if should_timeout:
            return timeout_transport(request)
        return super().handle_request(request)
