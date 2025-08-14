import os
from typing import Any, Dict, List, Optional

from langchain.chat_models import init_chat_model


class ModelProviderConfig:
    def __init__(
        self,
        name: str,
        provider_id: str,
        required_env_vars: List[str],
        optional_env_vars: Optional[List[str]] = None,
        init_kwargs: Optional[Dict[str, Any]] = None,
    ):
        self.name = name
        self.provider_id = provider_id
        self.required_env_vars = required_env_vars
        self.optional_env_vars = optional_env_vars or []
        self.init_kwargs = init_kwargs or {}


# Define supported model providers and their configurations
MODEL_PROVIDERS = {
    "openai": ModelProviderConfig(
        name="OpenAI",
        provider_id="openai",
        required_env_vars=["OPENAI_API_KEY"],
        init_kwargs={},
    ),
    "google_genai": ModelProviderConfig(
        name="Google Gemini",
        provider_id="google_genai",
        required_env_vars=["GOOGLE_API_KEY"],
        init_kwargs={},
    ),
    "anthropic": ModelProviderConfig(
        name="Anthropic",
        provider_id="anthropic",
        required_env_vars=["ANTHROPIC_API_KEY"],
        init_kwargs={},
    ),
    "azure_openai": ModelProviderConfig(
        name="Azure OpenAI",
        provider_id="azure_openai",
        required_env_vars=["AZURE_OPENAI_API_KEY", "AZURE_OPENAI_ENDPOINT"],
        optional_env_vars=["AZURE_OPENAI_API_VERSION"],
        init_kwargs={},
    ),
    "cohere": ModelProviderConfig(
        name="Cohere",
        provider_id="cohere",
        required_env_vars=["COHERE_API_KEY"],
        init_kwargs={},
    ),
    "bedrock": ModelProviderConfig(
        name="AWS Bedrock",
        provider_id="bedrock",
        required_env_vars=["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"],
        optional_env_vars=["AWS_DEFAULT_REGION", "AWS_REGION"],
        init_kwargs={},
    ),
    "ollama": ModelProviderConfig(
        name="Ollama",
        provider_id="ollama",
        required_env_vars=[],
        optional_env_vars=["OLLAMA_BASE_URL"],
        init_kwargs={},
    ),
}


class ModelProviderError(Exception):
    """Exception raised for model provider related errors."""

    pass


def _map_generic_api_key(provider_key: str):
    """
    Map generic API_KEY environment variable to provider-specific variable.
    
    Args:
        provider_key: Key identifying the provider
    """
    generic_api_key = os.getenv("API_KEY")
    if not generic_api_key:
        return
    
    # Mapping of provider to their primary API key environment variable
    provider_api_key_map = {
        "openai": "OPENAI_API_KEY",
        "google_genai": "GOOGLE_API_KEY", 
        "anthropic": "ANTHROPIC_API_KEY",
        "azure_openai": "AZURE_OPENAI_API_KEY",
        "cohere": "COHERE_API_KEY",
        "bedrock": "AWS_ACCESS_KEY_ID",  # For Bedrock, we'll map to the access key
        "ollama": None  # Ollama doesn't need an API key
    }
    
    target_env_var = provider_api_key_map.get(provider_key)
    if target_env_var and not os.getenv(target_env_var):
        # Only set if the specific env var is not already set
        os.environ[target_env_var] = generic_api_key


def validate_provider_env_vars(provider_key: str) -> Dict[str, str]:
    """
    Validate that required environment variables are set for a provider.

    Args:
        provider_key: Key identifying the provider (e.g., 'openai', 'google_genai')

    Returns:
        Dict of environment variables that are set

    Raises:
        ModelProviderError: If required environment variables are missing
    """
    if provider_key not in MODEL_PROVIDERS:
        raise ModelProviderError(f"Unknown provider: {provider_key}")

    # Try to map generic API_KEY to provider-specific variable
    _map_generic_api_key(provider_key)

    config = MODEL_PROVIDERS[provider_key]
    missing_vars = []
    env_vars = {}

    # Check required environment variables
    for var in config.required_env_vars:
        value = os.getenv(var)
        if not value:
            missing_vars.append(var)
        else:
            env_vars[var] = value

    if missing_vars:
        raise ModelProviderError(f"Missing required environment variables for {config.name}: {', '.join(missing_vars)}")

    # Collect optional environment variables if they exist
    for var in config.optional_env_vars:
        value = os.getenv(var)
        if value:
            env_vars[var] = value

    return env_vars


def get_available_providers() -> List[str]:
    """
    Get list of providers that have their required environment variables set.

    Returns:
        List of provider keys that are available
    """
    available = []
    for provider_key in MODEL_PROVIDERS:
        try:
            validate_provider_env_vars(provider_key)
            available.append(provider_key)
        except ModelProviderError:
            continue
    return available


def get_provider_info(provider_key: str) -> Dict[str, Any]:
    """
    Get information about a specific provider.

    Args:
        provider_key: Key identifying the provider

    Returns:
        Dictionary with provider information

    Raises:
        ModelProviderError: If provider is unknown
    """
    if provider_key not in MODEL_PROVIDERS:
        raise ModelProviderError(f"Unknown provider: {provider_key}")

    config = MODEL_PROVIDERS[provider_key]
    try:
        env_vars = validate_provider_env_vars(provider_key)
        is_available = True
        missing_vars = []
    except ModelProviderError:
        is_available = False
        env_vars = {}
        # Extract missing vars from error message
        missing_vars = [var for var in config.required_env_vars if not os.getenv(var)]

    return {
        "name": config.name,
        "provider_id": config.provider_id,
        "is_available": is_available,
        "required_env_vars": config.required_env_vars,
        "optional_env_vars": config.optional_env_vars,
        "missing_env_vars": missing_vars,
        "set_env_vars": list(env_vars.keys()),
    }


def initialize_model(model_name: str, provider_key: str, **kwargs):
    """
    Initialize a chat model with the specified provider.

    Args:
        model_name: Name of the model (e.g., 'gpt-4o', 'gemini-2.0-flash')
        provider_key: Key identifying the provider (e.g., 'openai', 'google_genai')
        **kwargs: Additional keyword arguments to pass to init_chat_model

    Returns:
        Initialized chat model instance

    Raises:
        ModelProviderError: If provider is unknown or environment variables are missing
    """
    if provider_key not in MODEL_PROVIDERS:
        raise ModelProviderError(f"Unknown provider: {provider_key}")

    # Validate environment variables
    validate_provider_env_vars(provider_key)

    config = MODEL_PROVIDERS[provider_key]

    # Merge provider-specific kwargs with user-provided kwargs
    init_kwargs = {**config.init_kwargs, **kwargs}

    try:
        model = init_chat_model(model_name, model_provider=config.provider_id, **init_kwargs)
        return model
    except Exception as e:
        raise ModelProviderError(f"Failed to initialize {config.name} model '{model_name}': {str(e)}")


def get_model_config_from_env() -> tuple[str, str]:
    """
    Get model configuration from environment variables.

    Returns:
        Tuple of (model_name, provider_key)

    Raises:
        ModelProviderError: If MODEL_NAME or MODEL_PROVIDER are not set
    """
    model_name = os.getenv("MODEL_NAME")
    provider_key = os.getenv("MODEL_PROVIDER")

    if not model_name:
        raise ModelProviderError(
            "MODEL_NAME environment variable is required. Please set MODEL_NAME in your .env file."
        )

    if not provider_key:
        raise ModelProviderError(
            "MODEL_PROVIDER environment variable is required. Please set MODEL_PROVIDER in your .env file."
        )

    if provider_key not in MODEL_PROVIDERS:
        available_providers = list(MODEL_PROVIDERS.keys())
        raise ModelProviderError(
            f"Unknown provider '{provider_key}'. Available providers: {', '.join(available_providers)}"
        )

    return model_name, provider_key


def list_all_providers() -> Dict[str, Dict[str, Any]]:
    """
    List all configured providers with their status and information.

    Returns:
        Dictionary mapping provider keys to their information
    """
    return {key: get_provider_info(key) for key in MODEL_PROVIDERS}
