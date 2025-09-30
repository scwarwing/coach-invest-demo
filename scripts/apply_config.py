#!/usr/bin/env python3
"""
Apply environment configuration to all project files.
This script reads from .env and updates all configuration files with the actual values.
"""

import re
import shutil
import sys
from pathlib import Path

try:
    from scripts.load_env import get_config, validate_config
except ImportError:
    print("❌ Could not import load_env module")
    sys.exit(1)


def backup_file(file_path: Path) -> Path:
    """Create a backup of the file before modifying."""
    backup_path = file_path.with_suffix(file_path.suffix + ".backup")
    shutil.copy2(file_path, backup_path)
    return backup_path


def apply_config_to_file(
    file_path: Path, config: dict[str, str], patterns: dict[str, str]
) -> bool:
    """Apply configuration to a single file using pattern replacement."""
    if not file_path.exists():
        print(f"⏭️  File not found: {file_path}")
        return False

    try:
        content = file_path.read_text(encoding="utf-8")
        original_content = content

        # Apply each pattern replacement
        for pattern, replacement_key in patterns.items():
            if replacement_key in config:
                replacement_value = config[replacement_key]
                content = re.sub(pattern, replacement_value, content)

        if content != original_content:
            # Create backup
            backup_path = backup_file(file_path)
            print(f"📄 Backup created: {backup_path}")

            # Write updated content
            file_path.write_text(content, encoding="utf-8")
            print(f"✅ Updated: {file_path}")
            return True
        print(f"⏭️  No changes needed: {file_path}")
        return False

    except (OSError, UnicodeDecodeError, UnicodeEncodeError) as e:
        print(f"❌ Error processing {file_path}: {e}")
        return False


def apply_frontend_env_files(config: dict[str, str]) -> None:
    """Create frontend environment files from templates."""
    frontend_dir = Path("frontend")

    # Environment file template
    env_template = f"""# Auto-generated from .env configuration
REACT_APP_API_URL={config["REACT_APP_API_URL"]}
REACT_APP_API_KEY={config["REACT_APP_API_KEY"]}
REACT_APP_ENVIRONMENT={{environment}}
REACT_APP_DEBUG={config.get("DEBUG", "false")}
"""

    # Create development environment file
    dev_env_path = frontend_dir / ".env.development"
    dev_content = env_template.format(environment="development")
    dev_env_path.write_text(dev_content, encoding="utf-8")
    print(f"✅ Created: {dev_env_path}")

    # Create production environment file
    prod_env_path = frontend_dir / ".env.production"
    prod_content = env_template.format(environment="production")
    prod_env_path.write_text(prod_content, encoding="utf-8")
    print(f"✅ Created: {prod_env_path}")


def main() -> bool:
    """Main function to apply configuration to all files."""
    print("🔧 Applying environment configuration to project files...")
    print("=" * 60)

    # Load and validate configuration
    config = get_config()

    if not validate_config(config):
        print("\n❌ Configuration validation failed!")
        print("Please update your .env file with valid values before proceeding.")
        return False

    print("\n📋 Using configuration:")
    print(f"   API Gateway URL: {config['AWS_API_GATEWAY_URL']}")
    print(f"   AWS Region: {config['AWS_REGION']}")
    print(f"   S3 Bucket: {config.get('AWS_S3_BUCKET', 'not set')}")

    # Define file patterns to update
    file_configs = [
        # Frontend API service
        {
            "file": Path("frontend/src/services/api.ts"),
            "patterns": {
                r"https://your-api-gateway-id\.execute-api\.your-region\.amazonaws\.com/dev": "AWS_API_GATEWAY_URL"
            },
        },
        # Deployment scripts
        {
            "file": Path("frontend/deploy/aws-deploy.js"),
            "patterns": {
                r"https://your-api-gateway-id\.execute-api\.your-region\.amazonaws\.com/dev": "AWS_API_GATEWAY_URL"
            },
        },
        {
            "file": Path("frontend/deploy/simple-deploy.js"),
            "patterns": {
                r"https://your-api-gateway-id\.execute-api\.your-region\.amazonaws\.com/dev": "AWS_API_GATEWAY_URL"
            },
        },
        {
            "file": Path("frontend/deploy/deploy.sh"),
            "patterns": {
                r"https://your-api-gateway-id\.execute-api\.your-region\.amazonaws\.com/dev": "AWS_API_GATEWAY_URL"
            },
        },
        # Start scripts
        {
            "file": Path("frontend/start-local.sh"),
            "patterns": {
                r"https://your-api-gateway-id\.execute-api\.your-region\.amazonaws\.com/dev": "AWS_API_GATEWAY_URL"
            },
        },
        {
            "file": Path("frontend/start-local.bat"),
            "patterns": {
                r"https://your-api-gateway-id\.execute-api\.your-region\.amazonaws\.com/dev": "AWS_API_GATEWAY_URL"
            },
        },
    ]

    print("\n🔄 Updating configuration files...")
    updated_count = 0

    for file_config in file_configs:
        if apply_config_to_file(file_config["file"], config, file_config["patterns"]):
            updated_count += 1

    # Create frontend environment files
    print("\n📝 Creating frontend environment files...")
    apply_frontend_env_files(config)

    print("\n📊 Summary:")
    print(f"   Configuration files updated: {updated_count}")
    print("   Environment files created: 2")

    print("\n✅ Configuration applied successfully!")
    print("🔒 Your actual API Gateway URL and keys are now configured.")
    print("⚠️  Remember: Never commit .env files to version control!")

    return True


if __name__ == "__main__":
    import sys

    # Check if .env file exists
    if not Path(".env").exists():
        print("❌ .env file not found!")
        print("Please copy .env.example to .env and configure your values:")
        print("   cp .env.example .env")
        print("   # Edit .env with your actual AWS values")
        sys.exit(1)

    success = main()
    sys.exit(0 if success else 1)
