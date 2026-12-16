class ProviderError(RuntimeError):
    """Base class for external provider failures."""


class ProviderConfigurationError(ProviderError):
    """Required provider credentials or configuration are missing."""


class TransientProviderError(ProviderError):
    """Retryable timeout, rate limit, or server-side provider error."""


class PermanentProviderError(ProviderError):
    """Non-retryable request/authentication error."""
