from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from past_client import PastClient, PastConfigError, text


class DeleteDataPointTool(Tool):
    """DELETE /api/v1/data-points/{sourceId}: delete one data point and the memory made from it."""

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        source_id = text(tool_parameters, "sourceId")
        if source_id is None:
            raise PastConfigError("Source ID is empty.")

        result = PastClient.from_credentials(self.runtime.credentials).delete_data_point(source_id)

        yield self.create_text_message(
            f"past dev started to delete data point {source_id} (operation {result.get('operationId', 'unknown')})."
        )
        yield self.create_json_message(result)
