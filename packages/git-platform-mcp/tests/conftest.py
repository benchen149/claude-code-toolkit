import pytest


class FakeRun:
    """Stands in for runner.run. Responses are matched by args prefix."""

    def __init__(self, responses=None):
        self.responses = dict(responses or {})
        self.calls: list[list[str]] = []
        self._kwargs: list[dict] = []

    def __call__(self, args, cwd=None, timeout=60.0, ok_codes=(0,)):
        self.calls.append(list(args))
        self._kwargs.append({"cwd": cwd, "timeout": timeout, "ok_codes": ok_codes})
        for prefix, response in self.responses.items():
            if tuple(args[: len(prefix)]) == prefix:
                if isinstance(response, Exception):
                    raise response
                return response
        raise AssertionError(f"unexpected command: {args}")

    def kwargs_for(self, prefix):
        prefix = list(prefix)
        for args, kw in zip(reversed(self.calls), reversed(self._kwargs)):
            if args[: len(prefix)] == prefix:
                return kw
        raise AssertionError(f"no call starting with {prefix}")


@pytest.fixture
def fake_run():
    return FakeRun
