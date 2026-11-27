class AIError(Exception):
    """Base class for all AI-layer errors."""


class AIConfigurationError(AIError):
    """Missing key, missing SDK or unknown provider. The message tells the user how to fix it."""


class AIRequestError(AIError):
    """The provider call failed (network, quota, timeout, empty reply)."""


class AIResponseFormatError(AIError):
    """The model replied, but not in the structure we asked for."""
