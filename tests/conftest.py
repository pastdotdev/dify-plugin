import json
import os
import sys
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT))

FAKE_KEY = "past_sk_test_not_a_real_key"


class FakeApi:
    """Records each request and answers from a queue of (status, body, headers)."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.responses: list[tuple[int, object, dict[str, str]]] = []
        self.sleeps: list[float] = []

    def answer(self, status: int, body: object = None, headers: dict[str, str] | None = None) -> None:
        self.responses.append((status, body, headers or {}))

    def body(self, index: int = -1) -> dict:
        return json.loads(self.requests[index].content)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        status, body, headers = self.responses.pop(0)
        content = b"" if body is None else json.dumps(body).encode()
        return httpx.Response(status, content=content, headers={"Content-Type": "application/json", **headers})


@pytest.fixture
def fake_api(monkeypatch: pytest.MonkeyPatch) -> FakeApi:
    import past_client

    api = FakeApi()
    transport = httpx.MockTransport(api.handler)
    original: Callable = past_client.PastClient.__init__

    def init(self, api_key, api_host=None, **_ignored):
        original(self, api_key, api_host, transport=transport, sleep=api.sleeps.append)

    monkeypatch.setattr(past_client.PastClient, "__init__", init)
    return api


@pytest.fixture
def plugin_cwd(monkeypatch: pytest.MonkeyPatch) -> Path:
    """The Dify loader reads YAML paths relative to the plugin root."""
    monkeypatch.chdir(PLUGIN_ROOT)
    return PLUGIN_ROOT


def make_tool(tool_class, user_id: str | None = "dify-user-1", api_host: str | None = None):
    from dify_plugin.core.runtime import Session
    from dify_plugin.entities.tool import ToolRuntime

    credentials = {"api_key": FAKE_KEY}
    if api_host is not None:
        credentials["api_host"] = api_host
    return tool_class(
        runtime=ToolRuntime(credentials=credentials, user_id=user_id, session_id=None),
        session=Session.empty_session(),
    )


def run(tool, parameters: dict) -> list:
    return list(tool.invoke(dict(parameters)))


os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
