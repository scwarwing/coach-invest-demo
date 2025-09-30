#!/usr/bin/env python3
"""
Environment variable loader for LLM Investing Coach.
Loads configuration from .env file and provides it to other scripts.
"""

import os
from pathlib import Path

# Constants
MIN_MASK_LENGTH = 8


def load_env_file(env_file: Path = Path(".env")) -> dict[str, str]:
    """Load environment variables from a .env file."""
    env_vars = {}

    if not env_file.exists():
        print(f"⚠️  Environment file not found: {env_file}")
        print("   Copy .env.example to .env and configure your values")
        return env_vars

    try:
        with Path(env_file).open(encoding="utf-8") as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()

                # Skip empty lines and comments
                if not line or line.startswith("#"):
                    continue

                # Parse KEY=VALUE format
                if "=" in line:
                    key, value = line.split("=", 1)
                    key = key.strip()
                    value = value.strip()

                    # Remove quotes if present
                    if (value.startswith('"') and value.endswith('"')) or (
                        value.startswith("'") and value.endswith("'")
                    ):
                        value = value[1:-1]

                    # Handle variable substitution ${VAR}
                    if "${" in value and "}" in value:
                        import re

                        def replace_var(match):
                            var_name = match.group(1)
                            return env_vars.get(
                                var_name, os.environ.get(var_name, match.group(0))
                            )

                        value = re.sub(r"\$\{([^}]+)\}", replace_var, value)

                    env_vars[key] = value
                    # Also set in os.environ for other scripts
                    os.environ[key] = value
                else:
                    print(f"⚠️  Invalid line {line_num} in {env_file}: {line}")

    except Exception as e:
        print(f"❌ Error loading {env_file}: {e}")

    return env_vars


def get_config() -> dict[str, str]:
    """Get configuration with fallbacks."""
    # Load from .env file first
    config = load_env_file()

    # Provide defaults for required values
    defaults = {
        "AWS_API_GATEWAY_URL": "https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev",
        "AWS_API_GATEWAY_KEY": "your-api-gateway-key-here",
        "AWS_REGION": "us-east-1",
        "AWS_S3_BUCKET": "your-frontend-bucket-name",
        "REACT_APP_ENVIRONMENT": "development",
        "DEBUG": "false",
        "LOG_LEVEL": "info",
    }

    # Apply defaults for missing values
    for key, default_value in defaults.items():
        if key not in config:
            config[key] = os.environ.get(key, default_value)

    # Ensure REACT_APP_* variables are set
    config["REACT_APP_API_URL"] = config.get(
        "REACT_APP_API_URL", config["AWS_API_GATEWAY_URL"]
    )
    config["REACT_APP_API_KEY"] = config.get(
        "REACT_APP_API_KEY", config["AWS_API_GATEWAY_KEY"]
    )

    return config


def print_config(config: dict[str, str] | None = None) -> None:
    """Print current configuration (masking sensitive values)."""
    if config is None:
        config = get_config()

    print("🔧 Current Configuration:")
    print("=" * 50)

    for key, value in sorted(config.items()):
        # Mask sensitive values
        if any(
            sensitive in key.lower()
            for sensitive in ["key", "secret", "password", "token"]
        ):
            if value and value != "your-api-gateway-key-here":
                masked_value = (
                    value[:8] + "*" * (len(value) - 8)
                    if len(value) > MIN_MASK_LENGTH
                    else "*" * len(value)
                )
                print(f"  {key}: {masked_value}")
            else:
                print(f"  {key}: {value}")
        else:
            print(f"  {key}: {value}")


def validate_config(config: dict[str, str] | None = None) -> bool:
    """Validate that required configuration is present."""
    if config is None:
        config = get_config()

    required_vars = ["AWS_API_GATEWAY_URL", "AWS_API_GATEWAY_KEY", "AWS_REGION"]

    missing_vars = []
    placeholder_vars = []

    for var in required_vars:
        value = config.get(var, "")
        if not value:
            missing_vars.append(var)
        elif "your-" in value.lower() or "example" in value.lower():
            placeholder_vars.append(var)

    if missing_vars:
        print(f"❌ Missing required environment variables: {', '.join(missing_vars)}")
        return False

    if placeholder_vars:
        print(f"⚠️  Placeholder values detected: {', '.join(placeholder_vars)}")
        print("   Please update .env with your actual AWS values")
        return False

    print("✅ Configuration validation passed!")
    return True


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "validate":
        config = get_config()
        print_config(config)
        print()
        is_valid = validate_config(config)
        sys.exit(0 if is_valid else 1)
    else:
        config = get_config()
        print_config(config)
