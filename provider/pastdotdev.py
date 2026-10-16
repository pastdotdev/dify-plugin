from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from past_client import PastApiError, PastClient, PastConfigError, PastConnectionError


class PastdotdevProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        # GET /api/v1/audiences spends no credits, so it is the connection test.
        try:
            PastClient.from_credentials(credentials).list_audiences()
        except PastApiError as error:
            if error.status in (401, 403):
                raise ToolProviderCredentialValidationError(
                    f"past dev refused the API key ({error.code}). Use a project API key that starts with past_sk_."
                ) from error
            raise ToolProviderCredentialValidationError(str(error)) from error
        except (PastConfigError, PastConnectionError) as error:
            raise ToolProviderCredentialValidationError(str(error)) from error
