from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from past_client import (
    PastClient,
    PastConfigError,
    json_value,
    new_idempotency_key,
    resolve_identity,
    text,
)


class IngestTool(Tool):
    """POST /api/v1/ingest: send one data point to past dev."""

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        content = text(tool_parameters, "content")
        if content is None:
            raise PastConfigError("Content is empty. past dev refuses empty content.")

        body: dict[str, Any] = {"content": content}
        identity = resolve_identity(tool_parameters, self.runtime.user_id, required=False)
        if identity is not None:
            body["identity"] = identity
        for name in ("timestamp", "id", "audience", "label"):
            value = text(tool_parameters, name)
            if value is not None:
                body[name] = value
        metadata = json_value(tool_parameters, "metadata", "Metadata")
        if metadata is not None:
            body["metadata"] = metadata
        body["idempotencyKey"] = text(tool_parameters, "idempotencyKey") or new_idempotency_key()

        result = PastClient.from_credentials(self.runtime.credentials).ingest(body)

        source_id = result.get("sourceId", body.get("id", ""))
        if result.get("unchanged"):
            summary = f"past dev already had data point {source_id} with this content. Nothing changed."
        else:
            summary = f"past dev accepted data point {source_id} (status: {result.get('status', 'queued')})."
        yield self.create_text_message(summary)
        yield self.create_json_message(result)
