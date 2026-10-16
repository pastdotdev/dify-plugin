"""Checks that the YAML definitions load the way the Dify runtime loads them."""

from pathlib import Path

import yaml
from conftest import PLUGIN_ROOT


def test_the_provider_and_its_tools_load(plugin_cwd):
    from dify_plugin.entities.tool import ToolProviderConfiguration

    provider = yaml.safe_load(Path("provider/pastdotdev.yaml").read_text())
    configuration = ToolProviderConfiguration(**provider)

    assert configuration.identity.label.en_us == "past dev"
    assert [tool.identity.name for tool in configuration.tools] == ["ingest", "recall", "delete_data_point"]
    credentials = {item.name: item for item in configuration.credentials_schema}
    assert credentials["api_key"].type.value == "secret-input"
    assert credentials["api_key"].required is True
    assert credentials["api_host"].required is False
    assert credentials["api_host"].default == "https://api.past.dev"


def test_the_model_never_sets_the_identity(plugin_cwd):
    from dify_plugin.entities.tool import ToolProviderConfiguration

    provider = yaml.safe_load(Path("provider/pastdotdev.yaml").read_text())
    for tool in ToolProviderConfiguration(**provider).tools:
        for parameter in tool.parameters:
            if parameter.name in ("identity", "identitySource", "audience", "id", "metadata", "idempotencyKey"):
                assert parameter.form.value == "form", f"{tool.identity.name}.{parameter.name} must be set by the builder"


def test_parameter_names_are_the_api_field_names(plugin_cwd):
    names = {}
    for path in Path("tools").glob("*.yaml"):
        tool = yaml.safe_load(path.read_text())
        names[tool["identity"]["name"]] = {parameter["name"] for parameter in tool["parameters"]}

    assert names["ingest"] == {
        "content", "timestamp", "identity", "id", "audience", "label", "metadata", "idempotencyKey", "identitySource",
    }
    assert names["recall"] == {
        "query", "identity", "limit", "level", "maxTokens", "queryTimestamp", "occurredFrom", "occurredTo", "sort",
        "identitySource",
    }
    assert names["delete_data_point"] == {"sourceId"}


def test_each_python_file_holds_exactly_one_tool_or_provider(plugin_cwd):
    from dify_plugin import Tool, ToolProvider
    from dify_plugin.core.utils.class_loader import load_single_subclass_from_source

    for name in ("ingest", "recall", "delete_data_point"):
        load_single_subclass_from_source(
            module_name=f"tools.{name}", script_path=str(PLUGIN_ROOT / "tools" / f"{name}.py"), parent_type=Tool
        )
    load_single_subclass_from_source(
        module_name="provider.pastdotdev",
        script_path=str(PLUGIN_ROOT / "provider" / "pastdotdev.py"),
        parent_type=ToolProvider,
    )


def test_the_manifest_names_the_plugin(plugin_cwd):
    manifest = yaml.safe_load(Path("manifest.yaml").read_text())

    assert manifest["name"] == "pastdotdev"
    assert manifest["author"] == "pastdotdev"
    assert manifest["label"]["en_US"] == "past dev"
    assert manifest["description"]["en_US"].startswith("past dev is a memory API for AI agents")
    assert manifest["privacy"] == "PRIVACY.md"
    assert Path("PRIVACY.md").is_file()
    assert Path("_assets", manifest["icon"]).is_file()
