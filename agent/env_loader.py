"""
Environment variable loader module.

This module handles loading environment variables from different sources:
- .env file when running locally
- Kubernetes secrets when running in a cluster
"""

import os
import logging
from pathlib import Path
from typing import Optional

# Set up logging
logger = logging.getLogger(__name__)


def is_running_in_kubernetes() -> bool:
    """
    Detect if the application is running inside a Kubernetes cluster.
    
    Returns:
        bool: True if running in Kubernetes, False otherwise
    """
    # Check for Kubernetes service account directory
    k8s_sa_path = Path("/var/run/secrets/kubernetes.io/serviceaccount")
    if k8s_sa_path.exists():
        logger.info("Detected Kubernetes environment: service account directory found")
        return True
    
    # Check for Kubernetes environment variables
    k8s_env_vars = [
        "KUBERNETES_SERVICE_HOST",
        "KUBERNETES_SERVICE_PORT",
        "KUBERNETES_PORT"
    ]
    
    for env_var in k8s_env_vars:
        if os.getenv(env_var):
            logger.info(f"Detected Kubernetes environment: {env_var} found")
            return True
    
    # Check if running in a Pod (common environment variable pattern)
    if os.getenv("POD_NAME") or os.getenv("POD_NAMESPACE"):
        logger.info("Detected Kubernetes environment: Pod environment variables found")
        return True
    
    logger.info("Local environment detected")
    return False


def load_from_dotenv() -> None:
    """
    Load environment variables from .env file for local development.
    """
    try:
        from dotenv import load_dotenv
        env_file = Path(__file__).parent / ".env"
        
        # Look for .env file in current directory, parent directory, or agent directory
        possible_env_files = [
            env_file,  # agent/.env
            Path(__file__).parent.parent / ".env",  # project root/.env
            Path(".env"),  # current working directory/.env
        ]
        
        env_file_found = None
        for possible_file in possible_env_files:
            if possible_file.exists():
                env_file_found = possible_file
                break
        
        if env_file_found:
            load_dotenv(env_file_found)
            logger.info(f"Loaded environment variables from {env_file_found}")
        else:
            logger.warning("No .env file found in expected locations")
            
    except ImportError:
        logger.error("python-dotenv package not available. Install it with: pip install python-dotenv")
        raise
    except Exception as e:
        logger.error(f"Error loading .env file: {e}")
        raise


def load_from_kubernetes_secrets() -> None:
    """
    Load environment variables from Kubernetes secrets.
    
    In Kubernetes, secrets are typically mounted as environment variables
    or as files in the container. This function handles the case where
    secrets are mounted as environment variables (which is the most common approach).
    
    If you need to load from mounted secret files, you can extend this function.
    """
    logger.info("Loading environment variables from Kubernetes secrets")
    
    # Kubernetes secrets are typically already available as environment variables
    # when properly configured in the deployment manifest.
    # We can optionally validate that required environment variables are present.
    
    required_k8s_env_vars = [
        "MODEL_NAME",
        "MODEL_PROVIDER",
        "API_KEY"
    ]
    
    missing_vars = []
    for var in required_k8s_env_vars:
        if not os.getenv(var):
            missing_vars.append(var)
    
    if missing_vars:
        logger.warning(f"Missing required environment variables in Kubernetes: {missing_vars}")
        logger.info("Make sure these are configured as secrets in your Kubernetes deployment")
    else:
        logger.info("Required environment variables are available from Kubernetes secrets")
    
    # Optional: Load from mounted secret files if needed
    # This would be useful if secrets are mounted as files instead of env vars
    _load_from_secret_files()


def _load_from_secret_files() -> None:
    """
    Load environment variables from mounted Kubernetes secret files.
    
    This is useful when secrets are mounted as files rather than environment variables.
    Common mount path is /etc/secrets/ or /var/secrets/
    """
    secret_paths = [
        Path("/etc/secrets"),
        Path("/var/secrets"),
        Path("/tmp/secrets")
    ]
    
    for secret_path in secret_paths:
        if not secret_path.exists():
            continue
            
        logger.info(f"Loading secrets from mounted path: {secret_path}")
        
        # Load each file in the secrets directory as an environment variable
        for secret_file in secret_path.iterdir():
            if secret_file.is_file():
                try:
                    with open(secret_file, 'r') as f:
                        content = f.read().strip()
                        env_var_name = secret_file.name.upper()
                        
                        # Only set if not already set (environment variables take precedence)
                        if not os.getenv(env_var_name):
                            os.environ[env_var_name] = content
                            logger.debug(f"Loaded {env_var_name} from secret file")
                            
                except Exception as e:
                    logger.warning(f"Failed to load secret from {secret_file}: {e}")


def load_environment_variables() -> None:
    """
    Main function to load environment variables based on the runtime environment.
    
    This function automatically detects whether the application is running
    locally or in a Kubernetes cluster and loads environment variables
    from the appropriate source.
    """
    logger.info("Initializing environment variable loading")
    
    if is_running_in_kubernetes():
        logger.info("Running in Kubernetes cluster - loading from secrets")
        load_from_kubernetes_secrets()
    else:
        logger.info("Running locally - loading from .env file")
        load_from_dotenv()
    
    logger.info("Environment variable loading completed")


# For backward compatibility, you can also call this function directly
def init():
    """Alias for load_environment_variables() for backward compatibility."""
    load_environment_variables()


if __name__ == "__main__":
    # For testing purposes
    logging.basicConfig(level=logging.INFO)
    load_environment_variables()
