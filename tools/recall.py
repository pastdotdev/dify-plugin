from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from past_client import (
    PastClient,
    PastConfigError,
    format_recall,
    resolve_identity,
    text,
    whole_number,
)


class RecallTool(Tool):
    """POST /api/v1/recall: read ranked memory for one identity."""

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        query = text(tool_parameters, "query")
        if query is None:
            raise PastConfigError("Query is empty.")
        identity = resolve_identity(tool_parameters, self.runtime.user_id, required=True)

        body: dict[str, Any] = {"query": query, "identity": identity}
        limit = whole_number(tool_parameters, "limit", "Limit")
        if limit is not None:
            if not 1 <= limit <= 200:
                raise PastConfigError("Limit must be between 1 and 200.")
            body["limit"] = limit
        level = text(tool_parameters, "level")
        max_tokens = whole_number(tool_parameters, "maxTokens", "Max tokens")
        if level is not None and max_tokens is not None:
            raise PastConfigError("Set Level or Max tokens, not both.")
        if level is not None:
            body["level"] = level
        if max_tokens is not None:
            if max_tokens < 1:
                raise PastConfigError("Max tokens must be 1 or more.")
            body["maxTokens"] = max_tokens
        for name in ("queryTimestamp", "occurredFrom", "occurredTo", "sort"):
            value = text(tool_parameters, name)
            if value is not None:
                body[name] = value

        result = PastClient.from_credentials(self.runtime.credentials).recall(body)

        yield self.create_text_message(format_recall(result, identity))
        yield self.create_json_message(result)
