"""Unit tests over a fake HTTP transport. They send nothing to past dev and spend no credits."""

import pytest
from conftest import FAKE_KEY, make_tool, run

from past_client import (
    PastApiError,
    PastConfigError,
    format_recall,
    normalize_api_host,
)

RECALL_RESPONSE = {
    "asOf": "2026-10-16T10:00:00Z",
    "usedEvidenceTokens": 42,
    "results": [
        {
            "id": "7a1c9a52-63b9-4d0c-8f9e-2f6a0b0d6a11",
            "rank": 1,
            "occurredAt": "2026-10-01T09:00:00Z",
            "content": "The customer prefers email over phone calls.",
            "artifact": {
                "id": "7a1c9a52-63b9-4d0c-8f9e-2f6a0b0d6a11",
                "kind": "observation",
                "occurredAt": "2026-10-01T09:00:00Z",
            },
            "sources": [
                {
                    "sourceId": "ticket-881",
                    "occurredAt": "2026-10-01T09:00:00Z",
                    "label": "Support ticket",
                    "excerpts": ["Please email me, I never pick up the phone."],
                }
            ],
        }
    ],
}


# --- API host -------------------------------------------------------------


def test_api_host_defaults_to_the_managed_service():
    assert normalize_api_host(None) == "https://api.past.dev"
    assert normalize_api_host("  ") == "https://api.past.dev"


def test_api_host_keeps_a_path_and_drops_the_trailing_slash():
    assert normalize_api_host("https://memory.example.com/past/") == "https://memory.example.com/past"


@pytest.mark.parametrize(
    "host",
    ["http://api.past.dev", "api.past.dev", "https://user:pw@api.past.dev", "https://api.past.dev/?x=1", "ftp://x"],
)
def test_api_host_refuses_anything_but_a_plain_https_address(host):
    with pytest.raises(PastConfigError):
        normalize_api_host(host)


# --- Credential validation ------------------------------------------------


def test_credential_validation_lists_audiences_and_spends_no_credits(fake_api):
    from provider.pastdotdev import PastdotdevProvider

    fake_api.answer(200, {"audiences": []})
    PastdotdevProvider()._validate_credentials({"api_key": FAKE_KEY, "api_host": "https://api.past.dev"})

    request = fake_api.requests[0]
    assert request.method == "GET"
    assert str(request.url) == "https://api.past.dev/api/v1/audiences"
    assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"


def test_credential_validation_reports_a_refused_key_without_echoing_it(fake_api):
    from dify_plugin.errors.tool import ToolProviderCredentialValidationError
    from provider.pastdotdev import PastdotdevProvider

    fake_api.answer(401, {"code": "unauthorized", "status": 401}, {"X-Request-Id": "req-1"})
    with pytest.raises(ToolProviderCredentialValidationError) as error:
        PastdotdevProvider()._validate_credentials({"api_key": FAKE_KEY})
    assert "unauthorized" in str(error.value)
    assert FAKE_KEY not in str(error.value)


def test_credential_validation_refuses_an_empty_key_before_any_request(fake_api):
    from dify_plugin.errors.tool import ToolProviderCredentialValidationError
    from provider.pastdotdev import PastdotdevProvider

    with pytest.raises(ToolProviderCredentialValidationError):
        PastdotdevProvider()._validate_credentials({"api_key": " "})
    assert fake_api.requests == []


# --- Ingest ---------------------------------------------------------------


def test_ingest_sends_the_api_fields_and_returns_text_and_json(fake_api):
    from tools.ingest import IngestTool

    result = {"projectId": 1, "ingestionId": "4f0f6a43-0000-4000-8000-000000000001", "sourceId": "note-1", "status": "queued"}
    fake_api.answer(202, result)
    messages = run(
        make_tool(IngestTool),
        {
            "content": "  Alice moved to Lyon in September.  ",
            "label": "Move",
            "timestamp": "2026-09-01T00:00:00Z",
            "identitySource": "fixed",
            "identity": "alice",
            "audience": "family",
            "id": "note-1",
            "metadata": '{"channel": "chat"}',
            "idempotencyKey": "",
        },
    )

    request = fake_api.requests[0]
    assert request.method == "POST"
    assert request.url.path == "/api/v1/ingest"
    body = fake_api.body()
    assert body["content"] == "Alice moved to Lyon in September."
    assert body["identity"] == "alice"
    assert body["audience"] == "family"
    assert body["id"] == "note-1"
    assert body["label"] == "Move"
    assert body["timestamp"] == "2026-09-01T00:00:00Z"
    assert body["metadata"] == {"channel": "chat"}
    assert body["idempotencyKey"].startswith("dify-")
    assert "note-1" in messages[0].message.text
    assert messages[1].message.json_object == result


def test_ingest_leaves_out_empty_fields(fake_api):
    from tools.ingest import IngestTool

    fake_api.answer(202, {"projectId": 1, "ingestionId": "x", "sourceId": "abc", "status": "queued"})
    run(make_tool(IngestTool), {"content": "A fact.", "identity": "", "audience": None, "metadata": ""})

    assert set(fake_api.body()) == {"content", "idempotencyKey"}


def test_ingest_can_use_the_dify_end_user_id_as_identity(fake_api):
    from tools.ingest import IngestTool

    fake_api.answer(202, {"projectId": 1, "ingestionId": "x", "sourceId": "abc", "status": "queued"})
    run(make_tool(IngestTool, user_id="end-user-77"), {"content": "A fact.", "identitySource": "dify_user", "identity": "ignored"})

    assert fake_api.body()["identity"] == "end-user-77"


def test_ingest_refuses_empty_content_and_bad_metadata_before_any_request(fake_api):
    from tools.ingest import IngestTool

    with pytest.raises(PastConfigError):
        run(make_tool(IngestTool), {"content": "   "})
    with pytest.raises(PastConfigError):
        run(make_tool(IngestTool), {"content": "A fact.", "metadata": "{not json"})
    assert fake_api.requests == []


def test_ingest_reports_an_unchanged_source(fake_api):
    from tools.ingest import IngestTool

    fake_api.answer(200, {"projectId": 1, "ingestionId": "x", "sourceId": "abc", "status": "completed", "unchanged": True})
    messages = run(make_tool(IngestTool), {"content": "A fact."})

    assert "Nothing changed" in messages[0].message.text


# --- Recall ---------------------------------------------------------------


def test_recall_sends_the_api_fields_and_returns_text_and_json(fake_api):
    from tools.recall import RecallTool

    fake_api.answer(200, RECALL_RESPONSE)
    messages = run(
        make_tool(RecallTool),
        {
            "query": "How does the customer want to be contacted?",
            "identity": "customer-9",
            "limit": 5.0,
            "level": "medium",
            "sort": "chronological",
            "occurredFrom": "2026-01-01T00:00:00Z",
            "occurredTo": "",
            "queryTimestamp": None,
        },
    )

    assert fake_api.requests[0].url.path == "/api/v1/recall"
    assert fake_api.body() == {
        "query": "How does the customer want to be contacted?",
        "identity": "customer-9",
        "limit": 5,
        "level": "medium",
        "sort": "chronological",
        "occurredFrom": "2026-01-01T00:00:00Z",
    }
    text = messages[0].message.text
    assert "prefers email" in text
    assert "ticket-881" in text
    assert "Please email me" in text
    assert messages[1].message.json_object == RECALL_RESPONSE


def test_recall_needs_an_identity_from_the_builder(fake_api):
    from tools.recall import RecallTool

    with pytest.raises(PastConfigError, match="Identity"):
        run(make_tool(RecallTool), {"query": "anything", "identity": ""})
    assert fake_api.requests == []


def test_recall_with_the_dify_user_id_fails_clearly_when_dify_gives_none(fake_api):
    from tools.recall import RecallTool

    with pytest.raises(PastConfigError, match="no user ID"):
        run(make_tool(RecallTool, user_id=None), {"query": "anything", "identitySource": "dify_user"})


def test_recall_refuses_level_and_max_tokens_together(fake_api):
    from tools.recall import RecallTool

    with pytest.raises(PastConfigError, match="not both"):
        run(make_tool(RecallTool), {"query": "q", "identity": "a", "level": "low", "maxTokens": 500})
    assert fake_api.requests == []


def test_recall_refuses_a_limit_out_of_range(fake_api):
    from tools.recall import RecallTool

    with pytest.raises(PastConfigError, match="Limit"):
        run(make_tool(RecallTool), {"query": "q", "identity": "a", "limit": 500})


def test_recall_text_says_when_nothing_matched():
    assert "found no memory" in format_recall({"results": []}, "alice")


def test_recall_text_marks_a_superseded_memory():
    response = {
        "results": [
            {
                "rank": 1,
                "occurredAt": "2026-01-01T00:00:00Z",
                "content": "Alice lives in Paris.",
                "artifact": {"kind": "claim", "occurredAt": "2026-01-01T00:00:00Z", "supersededAt": "2026-09-01T00:00:00Z"},
                "sources": [],
            }
        ]
    }
    assert "superseded 2026-09-01" in format_recall(response, "alice")


# --- Delete data point ----------------------------------------------------


def test_delete_data_point_escapes_the_source_id_in_the_path(fake_api):
    from tools.delete_data_point import DeleteDataPointTool

    receipt = {"operationId": "4f0f6a43-0000-4000-8000-000000000002", "ids": ["note 2026 #1"]}
    fake_api.answer(202, receipt)
    messages = run(make_tool(DeleteDataPointTool), {"sourceId": "note 2026 #1"})

    request = fake_api.requests[0]
    assert request.method == "DELETE"
    assert request.url.raw_path == b"/api/v1/data-points/note%202026%20%231"
    assert "note 2026 #1" in messages[0].message.text
    assert messages[1].message.json_object == receipt


def test_delete_data_point_sends_an_id_with_a_slash_in_the_body(fake_api):
    from tools.delete_data_point import DeleteDataPointTool

    fake_api.answer(202, {"operationId": "4f0f6a43-0000-4000-8000-000000000003", "ids": ["notes/2026"]})
    run(make_tool(DeleteDataPointTool), {"sourceId": "notes/2026"})

    request = fake_api.requests[0]
    assert request.method == "POST"
    assert request.url.path == "/api/v1/data-points/delete"
    assert fake_api.body() == {"ids": ["notes/2026"]}


# --- Errors and retries ---------------------------------------------------


def test_an_api_error_names_the_code_message_and_request_id_but_not_the_key(fake_api):
    from tools.recall import RecallTool

    fake_api.answer(402, {"code": "out-of-credits", "status": 402, "debugMessage": "No credits left."}, {"X-Request-Id": "req-42"})
    with pytest.raises(PastApiError) as error:
        run(make_tool(RecallTool), {"query": "q", "identity": "a"})

    message = str(error.value)
    assert "402 out-of-credits" in message
    assert "No credits left." in message
    assert "req-42" in message
    assert FAKE_KEY not in message
    assert len(fake_api.requests) == 1, "a 402 is never retried"


def test_a_400_is_never_retried(fake_api):
    from tools.recall import RecallTool

    fake_api.answer(400, {"code": "recall-range-invalid", "status": 400})
    with pytest.raises(PastApiError):
        run(make_tool(RecallTool), {"query": "q", "identity": "a"})
    assert len(fake_api.requests) == 1


def test_a_429_waits_for_retry_after_and_keeps_the_same_idempotency_key(fake_api):
    from tools.ingest import IngestTool

    fake_api.answer(429, {"code": "rate-limited", "status": 429}, {"Retry-After": "2"})
    fake_api.answer(202, {"projectId": 1, "ingestionId": "x", "sourceId": "abc", "status": "queued"})
    run(make_tool(IngestTool), {"content": "A fact."})

    assert len(fake_api.requests) == 2
    assert fake_api.sleeps == [2.0]
    assert fake_api.body(0)["idempotencyKey"] == fake_api.body(1)["idempotencyKey"]


def test_a_429_with_a_long_retry_after_is_not_retried(fake_api):
    from tools.recall import RecallTool

    fake_api.answer(429, {"code": "rate-limited", "status": 429}, {"Retry-After": "60"})
    with pytest.raises(PastApiError, match="429"):
        run(make_tool(RecallTool), {"query": "q", "identity": "a"})
    assert len(fake_api.requests) == 1


def test_retries_stop_after_two(fake_api):
    from tools.recall import RecallTool

    for _ in range(3):
        fake_api.answer(503, {"code": "unavailable", "status": 503})
    with pytest.raises(PastApiError, match="503"):
        run(make_tool(RecallTool), {"query": "q", "identity": "a"})
    assert len(fake_api.requests) == 3


def test_a_custom_api_host_is_used(fake_api):
    from tools.delete_data_point import DeleteDataPointTool

    fake_api.answer(202, {"operationId": "x", "ids": ["a"]})
    run(make_tool(DeleteDataPointTool, api_host="https://memory.example.com/"), {"sourceId": "a"})
    assert str(fake_api.requests[0].url) == "https://memory.example.com/api/v1/data-points/a"
