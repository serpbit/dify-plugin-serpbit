from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from tools import api


class SerpbitProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        try:
            api.check_key(credentials)
        except api.SerpbitError as e:
            raise ToolProviderCredentialValidationError(str(e)) from None
