"""Run the three tools once against the live past dev API.

It makes one connection test, one Ingest, one Recall and one Delete data point, so it spends a
small number of credits. The key comes from PAST_API_KEY in the environment, or from a
KEY=value file given with --env-file. The script never prints the key.

    python scripts/live_check.py [--env-file PATH]
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402
from dify_plugin.core.runtime import Session  # noqa: E402
from dify_plugin.entities.tool import ToolRuntime  # noqa: E402

from past_client import normalize_api_host  # noqa: E402
from provider.pastdotdev import PastdotdevProvider  # noqa: E402
from tools.delete_data_point import DeleteDataPointTool  # noqa: E402
from tools.ingest import IngestTool  # noqa: E402
from tools.recall import RecallTool  # noqa: E402


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        values[name.strip()] = value.strip().strip('"').strip("'")
    return values


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()

    settings = dict(os.environ)
    if args.env_file:
        settings.update(read_env_file(args.env_file.expanduser()))
    credentials = {"api_key": settings.get("PAST_API_KEY", ""), "api_host": settings.get("PAST_API_HOST", "")}
    if not credentials["api_key"]:
        print("Set PAST_API_KEY, or give --env-file.", file=sys.stderr)
        return 2

    def tool(cls):
        runtime = ToolRuntime(credentials=credentials, user_id="dify-live-check", session_id=None)
        return cls(runtime=runtime, session=Session.empty_session())

    run_id = uuid.uuid4().hex[:8]
    identity = f"dify-live-check-{run_id}"
    source_id = f"dify-live-check-{run_id}"

    PastdotdevProvider()._validate_credentials(credentials)
    print("1. Credentials: accepted (GET /api/v1/audiences).")

    messages = list(
        tool(IngestTool).invoke(
            {
                "content": f"The Dify plugin live check {run_id} ran on {datetime.now(UTC):%Y-%m-%d}. "
                "Its favourite colour is teal.",
                "label": "Dify plugin live check",
                "identity": identity,
                "id": source_id,
                "metadata": '{"origin": "dify-plugin-live-check"}',
            }
        )
    )
    print(f"2. Ingest: {messages[0].message.text}")

    # Ingest is processed in the background. Wait for this send to complete before the recall.
    # GET /api/v1/ingest/{ingestionId} spends no credits.
    ingestion_id = messages[1].message.json_object["ingestionId"]
    status = "processing"
    with httpx.Client(base_url=normalize_api_host(credentials["api_host"]), timeout=30) as http:
        for _ in range(60):
            response = http.get(
                f"/api/v1/ingest/{ingestion_id}", headers={"Authorization": f"Bearer {credentials['api_key']}"}
            )
            response.raise_for_status()
            status = response.json()["status"]
            if status != "processing":
                break
            time.sleep(5)
    print(f"   Ingestion {ingestion_id}: {status}.")

    messages = list(tool(RecallTool).invoke({"query": "What is the favourite colour?", "identity": identity, "limit": 3}))
    print(f"3. Recall: {len(messages[1].message.json_object.get('results', []))} result(s).")
    print("   " + messages[0].message.text.replace("\n", "\n   "))

    messages = list(tool(DeleteDataPointTool).invoke({"sourceId": source_id}))
    print(f"4. Delete data point: {messages[0].message.text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
