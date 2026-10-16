"""A small client for the past dev Memory API, shared by the provider and the tools.

This module defines no Tool or ToolProvider subclass: the Dify loader takes the one
subclass it finds in each tool and provider file, so those files keep exactly one.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

DEFAULT_API_HOST = "https://api.past.dev"
USER_AGENT = "pastdotdev-dify-plugin/0.1.0"

# Ingest and recall can take a few seconds. The plugin runtime stops a call at 120 seconds.
REQUEST_TIMEOUT = httpx.Timeout(60.0, connect=10.0)

# A 429 or a 503 is tried again at most this many times, and never for longer than this.
MAX_RETRIES = 2
MAX_RETRY_WAIT_SECONDS = 10.0

IDENTITY_SOURCE_FIXED = "fixed"
IDENTITY_SOURCE_DIFY_USER = "dify_user"


class PastConfigError(ValueError):
    """The tool settings or the credentials are not usable. Nothing was sent."""


class PastConnectionError(Exception):
    """past dev could not be reached, or it did not answer in time."""


class PastApiError(Exception):
    """past dev refused the request. The message names the code, never the key."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str | None,
        request_id: str | None,
    ) -> None:
        self.status = status
        self.code = code
        self.debug_message = message
        self.request_id = request_id
        text = f"past dev returned {status} {code}"
        if message:
            text += f": {message}"
        if request_id:
            text += f" (request id {request_id})"
        super().__init__(text)


def normalize_api_host(raw: Any) -> str:
    """Return the API host without a trailing slash. Only HTTPS hosts are accepted."""
    host = str(raw or "").strip() or DEFAULT_API_HOST
    parts = urlsplit(host)
    if parts.scheme != "https" or not parts.netloc:
        raise PastConfigError(
            "API host must be an HTTPS address, for example https://api.past.dev."
        )
    if parts.query or parts.fragment or "@" in parts.netloc:
        raise PastConfigError(
            "API host must be a plain HTTPS address, without credentials, a query or a fragment."
        )
    return f"https://{parts.netloc}{parts.path.rstrip('/')}"


class PastClient:
    """Calls the past dev Memory API with a project API key."""

    def __init__(
        self,
        api_key: str,
        api_host: str | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        key = (api_key or "").strip()
        if not key:
            raise PastConfigError("Set the past dev API key in the plugin credentials.")
        self._base_url = normalize_api_host(api_host)
        self._key = key
        self._transport = transport
        self._sleep = sleep

    @classmethod
    def from_credentials(
        cls,
        credentials: Mapping[str, Any],
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> PastClient:
        return cls(
            str(credentials.get("api_key") or ""),
            credentials.get("api_host"),
            transport=transport,
        )

    def list_audiences(self) -> dict[str, Any]:
        """GET /api/v1/audiences. It spends no credits, so it is also the connection test."""
        return self._request("GET", "/api/v1/audiences")

    def ingest(self, body: Mapping[str, Any]) -> dict[str, Any]:
        """POST /api/v1/ingest. Spends credits."""
        return self._request("POST", "/api/v1/ingest", body)

    def recall(self, body: Mapping[str, Any]) -> dict[str, Any]:
        """POST /api/v1/recall. Spends credits."""
        return self._request("POST", "/api/v1/recall", body)

    def delete_data_point(self, source_id: str) -> dict[str, Any]:
        """DELETE /api/v1/data-points/{sourceId}.

        The API does not decode "%2F" in that path, so an id that contains "/" goes to
        POST /api/v1/data-points/delete, which deletes the same data point by its id.
        """
        if "/" in source_id:
            return self._request("POST", "/api/v1/data-points/delete", {"ids": [source_id]})
        return self._request("DELETE", f"/api/v1/data-points/{quote(source_id, safe='')}")

    def _request(
        self, method: str, path: str, body: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self._key}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        with httpx.Client(
            base_url=self._base_url,
            timeout=REQUEST_TIMEOUT,
            transport=self._transport,
            follow_redirects=False,
        ) as http:
            attempt = 0
            while True:
                try:
                    response = http.request(method, path, headers=headers, json=body)
                except httpx.TimeoutException as error:
                    raise PastConnectionError(
                        f"past dev did not answer in time at {self._base_url}."
                    ) from error
                except httpx.HTTPError as error:
                    raise PastConnectionError(
                        f"Could not reach past dev at {self._base_url}: {type(error).__name__}."
                    ) from error

                if response.is_success:
                    if not response.content:
                        return {}
                    try:
                        payload = response.json()
                    except ValueError as error:
                        raise _api_error(response) from error
                    return payload if isinstance(payload, dict) else {"data": payload}

                wait = _retry_wait(response)
                if wait is not None and attempt < MAX_RETRIES:
                    attempt += 1
                    self._sleep(wait)
                    continue
                raise _api_error(response)


def _retry_wait(response: httpx.Response) -> float | None:
    """Return how long to wait before a retry, or None when the call must not be retried.

    Only 429 (rate limit) and 503 (unavailable) are retried. A 402 (out of credits) and
    every other 4xx are final.
    """
    if response.status_code not in (429, 503):
        return None
    header = response.headers.get("Retry-After", "").strip()
    try:
        wait = float(header) if header else 1.0
    except ValueError:
        wait = 1.0
    if wait > MAX_RETRY_WAIT_SECONDS:
        return None
    return max(wait, 0.0)


def _api_error(response: httpx.Response) -> PastApiError:
    code = f"http-{response.status_code}"
    message: str | None = None
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        code = str(payload.get("code") or code)
        raw = payload.get("debugMessage")
        message = str(raw) if raw else None
    return PastApiError(
        response.status_code,
        code,
        message,
        response.headers.get("X-Request-Id"),
    )


# ---------------------------------------------------------------------------
# Parameter helpers shared by the tools
# ---------------------------------------------------------------------------


def text(parameters: Mapping[str, Any], name: str) -> str | None:
    """Return a trimmed string parameter, or None when it is empty."""
    value = parameters.get(name)
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def whole_number(parameters: Mapping[str, Any], name: str, label: str) -> int | None:
    """Return a whole-number parameter, or None when it is empty."""
    value = parameters.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise PastConfigError(f"{label} must be a whole number.") from error
    if not number.is_integer():
        raise PastConfigError(f"{label} must be a whole number.")
    return int(number)


def resolve_identity(
    parameters: Mapping[str, Any], dify_user_id: str | None, *, required: bool
) -> str | None:
    """Return the identity the app builder chose. The model never sets it.

    The builder either types an identity (a fixed value, or a workflow variable) or tells
    the tool to use the Dify end-user ID of the person who runs the app.
    """
    source = text(parameters, "identitySource") or IDENTITY_SOURCE_FIXED
    if source == IDENTITY_SOURCE_DIFY_USER:
        if not dify_user_id:
            raise PastConfigError(
                "Identity source is the Dify end-user ID, but Dify gave no user ID for this run."
            )
        return dify_user_id
    if source != IDENTITY_SOURCE_FIXED:
        raise PastConfigError(f"Unknown identity source: {source}.")
    identity = text(parameters, "identity")
    if identity is None and required:
        raise PastConfigError(
            "Set Identity in the tool settings, or set Identity source to the Dify end-user ID."
        )
    return identity


def json_value(parameters: Mapping[str, Any], name: str, label: str) -> Any:
    """Parse a JSON text parameter. Return None when it is empty."""
    value = parameters.get(name)
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    if not value.strip():
        return None
    try:
        return json.loads(value)
    except ValueError as error:
        raise PastConfigError(f"{label} must be valid JSON.") from error


def new_idempotency_key() -> str:
    """A key for one tool run, so past dev processes a retried ingest one time only."""
    return f"dify-{uuid.uuid4()}"


def format_recall(response: Mapping[str, Any], identity: str) -> str:
    """Render a recall response as text for a model or a person to read."""
    results = response.get("results") or []
    if not results:
        return f"past dev found no memory for identity {identity} that matches this query."

    lines = [f"past dev recalled {len(results)} document(s) for identity {identity}."]
    for result in results:
        artifact = result.get("artifact") or {}
        header = f"[{result.get('rank', '?')}] {_day(result.get('occurredAt'))}"
        kind = artifact.get("kind")
        if kind:
            header += f" · {kind}"
        if artifact.get("supersededAt"):
            header += f" · superseded {_day(artifact['supersededAt'])}"
        lines.append("")
        lines.append(header)
        lines.append(str(result.get("content") or "").strip())
        sources = result.get("sources") or []
        if sources:
            lines.append("Sources:")
        for source in sources:
            entry = f"- {source.get('sourceId')} ({_day(source.get('occurredAt'))})"
            if source.get("label"):
                entry += f" {source['label']}"
            lines.append(entry)
            for excerpt in source.get("excerpts") or []:
                lines.append(f"  > {excerpt}")
    return "\n".join(lines)


def _day(value: Any) -> str:
    text_value = str(value or "")
    return text_value[:10] if len(text_value) >= 10 else text_value or "undated"
