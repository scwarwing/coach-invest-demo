#!/usr/bin/env python3
"""
Development scripts for the LLM Investing Coach AWS serverless application.

This script provides development tools for:
- Frontend: React TypeScript application
- Backend: AWS Lambda functions and infrastructure
- Testing: API endpoints and integration tests
"""

import shutil
import subprocess
import sys
from pathlib import Path

# Load environment configuration
try:
    from scripts.load_env import get_config

    CONFIG = get_config()
except ImportError:
    print("⚠️  Could not load environment configuration")
    CONFIG = {}

# Configuration Constants
REQUIRED_ARGS_COUNT = 2
FRONTEND_PORT = "3000"
NODEJS_DOWNLOAD_URL = "https://nodejs.org/"
API_GATEWAY_URL = CONFIG.get(
    "AWS_API_GATEWAY_URL",
    "https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev",
)

# Path Constants
DATA_DIR = Path("data")
FRONTEND_DIR = Path("frontend")
BACKEND_DIR = Path("backend")
DOCS_DIR = Path("docs")
TOOLS_DIR = Path("tools")


class DevScriptError(Exception):
    """Custom exception for development script errors."""


class CommandRunner:
    """Handles command execution with proper error handling."""

    @staticmethod
    def run(
        cmd: list[str], description: str, cwd: Path | None = None, *, check: bool = True
    ) -> subprocess.CompletedProcess:
        """Run a command and handle errors with proper Unicode handling."""
        print(f"🔄 {description}...")
        try:
            result = subprocess.run(
                cmd,
                check=check,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=cwd,
            )
            if result.stdout:
                print(result.stdout)
            if check and result.returncode == 0:
                print(f"✅ {description} completed successfully!")
            return result
        except subprocess.CalledProcessError as e:
            print(f"❌ Error: {e}")
            if e.stderr:
                print(f"stderr: {e.stderr}")
            if check:
                error_msg = f"Command failed: {description}"
                raise DevScriptError(error_msg) from e
            return subprocess.CompletedProcess(
                args=cmd,
                returncode=e.returncode,
                stdout=e.stdout or "",
                stderr=e.stderr or "",
            )

    @staticmethod
    def run_silent(cmd: list[str], cwd: Path | None = None) -> bool:
        """Run a command silently and return success status."""
        try:
            result = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                cwd=cwd,
            )
            return result.returncode == 0
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False


class ToolChecker:
    """Handles tool availability checking."""

    @staticmethod
    def is_installed(tool: str, version_flag: str = "--version") -> bool:
        """Check if a command-line tool is installed."""
        return CommandRunner.run_silent([tool, version_flag])

    @staticmethod
    def get_version(tool: str, version_flag: str = "--version") -> str | None:
        """Get version of a command-line tool."""
        try:
            result = subprocess.run(
                [tool, version_flag], check=False, capture_output=True, text=True
            )
            return result.stdout.strip() if result.returncode == 0 else None
        except FileNotFoundError:
            return None

    @staticmethod
    def get_npm_command() -> str:
        """Get the correct npm command for the current platform."""
        return "npm.cmd" if sys.platform == "win32" else "npm"

    @staticmethod
    def ensure_uv_installed() -> None:
        """Ensure uv is installed, exit if not found."""
        if not ToolChecker.is_installed("uv"):
            print("❌ uv is not installed. Please install it first:")
            print(
                '   Windows: powershell -c "irm https://astral.sh/uv/install.sh | iex"'
            )
            print("   macOS/Linux: curl -LsSf https://astral.sh/uv/install.sh | sh")
            sys.exit(1)


class DependencyManager:
    """Handles dependency management for the project."""

    @staticmethod
    def ensure_python_dependencies() -> None:
        """Ensure Python dependencies are installed."""
        print("📦 Checking Python dependencies...")

        if not Path(".venv").exists() or not Path("uv.lock").exists():
            print("📦 Installing Python dependencies...")
            try:
                CommandRunner.run(
                    ["uv", "sync", "--extra", "dev"], "Installing dependencies"
                )
            except DevScriptError:
                sys.exit(1)
        else:
            print("✅ Python dependencies are up to date")

    @staticmethod
    def ensure_frontend_dependencies() -> None:
        """Ensure frontend dependencies are installed."""
        if not FRONTEND_DIR.exists():
            print("❌ Frontend directory not found")
            return

        npm_cmd = ToolChecker.get_npm_command()
        if not ToolChecker.is_installed(npm_cmd):
            print("❌ npm not found. Please install Node.js first")
            print(f"   Download from: {NODEJS_DOWNLOAD_URL}")
            return

        node_modules = FRONTEND_DIR / "node_modules"
        if not node_modules.exists():
            print("📦 Installing frontend dependencies...")
            CommandRunner.run(
                [npm_cmd, "install"],
                "Installing frontend dependencies",
                cwd=FRONTEND_DIR,
            )
        else:
            print("✅ Frontend dependencies are up to date")


class ServiceManager:
    """Manages development services."""

    @staticmethod
    def start_frontend() -> None:
        """Start the frontend development server."""
        if not FRONTEND_DIR.exists():
            print("❌ Frontend directory not found")
            return

        print("🎨 Starting React frontend development server...")
        npm_cmd = ToolChecker.get_npm_command()

        try:
            npm_version = ToolChecker.get_version(npm_cmd)
            if not npm_version:
                print("❌ npm not found. Please install Node.js first")
                print(f"   Download from: {NODEJS_DOWNLOAD_URL}")
                return

            print(f"   Using npm version: {npm_version}")
            DependencyManager.ensure_frontend_dependencies()

            print("🚀 Starting frontend development server...")
            print(f"   Frontend: http://localhost:{FRONTEND_PORT}")
            print(f"   API Gateway: {API_GATEWAY_URL}")

            # Start React development server
            subprocess.run([npm_cmd, "start"], check=False, cwd=FRONTEND_DIR)

        except FileNotFoundError:
            print("❌ npm not found. Please install Node.js first")
            print(f"   Download from: {NODEJS_DOWNLOAD_URL}")
        except KeyboardInterrupt:
            print("\n🛑 Frontend stopped")

    @staticmethod
    def test_api_endpoints() -> None:
        """Test API Gateway endpoints."""
        print("🧪 Testing API Gateway endpoints...")

        endpoints = [
            ("Health Check", f"{API_GATEWAY_URL}/market"),
            (
                "Portfolio Data",
                f"{API_GATEWAY_URL}/portfolios?portfolio_id=demo_1_portfolio_1&limit=5",
            ),
            (
                "Market Data",
                f"{API_GATEWAY_URL}/market?action=get_current_prices&tickers=AAPL,GOOGL",
            ),
            (
                "Synthetic Portfolios",
                f"{API_GATEWAY_URL}/synthetic?user_id=demo_user_1",
            ),
        ]

        for name, url in endpoints:
            print(f"🔄 Testing {name}...")
            if CommandRunner.run_silent(["curl", "-s", "-f", url]):
                print(f"✅ {name} - OK")
            else:
                print(f"❌ {name} - Failed")

    @staticmethod
    def deploy_frontend() -> None:
        """Deploy frontend to AWS S3."""
        if not FRONTEND_DIR.exists():
            print("❌ Frontend directory not found")
            return

        print("🚀 Deploying frontend to AWS S3...")
        npm_cmd = ToolChecker.get_npm_command()

        try:
            # Build the frontend
            CommandRunner.run(
                [npm_cmd, "run", "build"],
                "Building frontend for production",
                cwd=FRONTEND_DIR,
            )

            # Deploy to AWS (if deploy script exists)
            deploy_script = FRONTEND_DIR / "deploy" / "aws-deploy.js"
            if deploy_script.exists():
                CommandRunner.run(
                    ["node", "deploy/aws-deploy.js"],
                    "Deploying to AWS S3",
                    cwd=FRONTEND_DIR,
                )
            else:
                print("⚠️ AWS deploy script not found. Manual deployment required.")
                print("   Run: aws s3 sync build/ s3://your-bucket-name --delete")

        except DevScriptError:
            print("❌ Frontend deployment failed")


class LintingManager:
    """Handles code linting and formatting."""

    @staticmethod
    def run_python_linting() -> None:
        """Run Python linting with ruff."""
        print("\n🐍 Python Linting:")

        # Run ruff check and format
        CommandRunner.run(
            ["uv", "run", "ruff", "check", "--fix"], "Ruff linting", check=False
        )
        CommandRunner.run(
            ["uv", "run", "ruff", "format"], "Ruff formatting", check=False
        )

    @staticmethod
    def run_frontend_linting() -> None:
        """Run frontend linting with ESLint and Prettier."""
        if not FRONTEND_DIR.exists():
            print("⚠️ Frontend directory not found. Skipping frontend linting...")
            return

        print("\n⚛️ Frontend Linting:")
        npm_cmd = ToolChecker.get_npm_command()

        if not ToolChecker.is_installed(npm_cmd):
            print("⚠️ npm not found. Skipping frontend linting...")
            return

        DependencyManager.ensure_frontend_dependencies()

        # Run ESLint and Prettier
        CommandRunner.run(
            [npm_cmd, "run", "lint:fix"],
            "ESLint auto-fix",
            cwd=FRONTEND_DIR,
            check=False,
        )
        CommandRunner.run(
            [npm_cmd, "run", "format"],
            "Prettier formatting",
            cwd=FRONTEND_DIR,
            check=False,
        )


class DevCommands:
    """Main command implementations."""

    @staticmethod
    def setup() -> None:
        """Set up the development environment."""
        print("🚀 Setting up LLM Investing Coach development environment...")

        ToolChecker.ensure_uv_installed()

        print("🔧 Setting up Python environment...")
        try:
            CommandRunner.run(
                ["uv", "sync", "--extra", "dev"], "Setting up Python environment"
            )
        except DevScriptError:
            print("💡 Try: Remove .venv manually and run setup again")
            return

        print("🔧 Setting up frontend dependencies...")
        DependencyManager.ensure_frontend_dependencies()

        print("\n🎉 Development environment setup complete!")
        print("\nNext steps:")
        print("1. Configure AWS CLI: aws configure")
        print("2. Start frontend: uv run scripts/dev.py frontend")
        print("3. Test APIs: uv run scripts/dev.py test")
        print(f"4. Frontend will be available at: http://localhost:{FRONTEND_PORT}")

    @staticmethod
    def start_frontend() -> None:
        """Start the frontend development server."""
        print("🚀 Starting LLM Investing Coach Frontend")
        print(f"   Frontend: http://localhost:{FRONTEND_PORT}")
        print(f"   API Gateway: {API_GATEWAY_URL}")
        print()

        DependencyManager.ensure_python_dependencies()
        ServiceManager.start_frontend()

    @staticmethod
    def test_apis() -> None:
        """Test API Gateway endpoints."""
        print("🧪 Testing API Gateway endpoints...")
        DependencyManager.ensure_python_dependencies()
        ServiceManager.test_api_endpoints()

    @staticmethod
    def run_tests() -> None:
        """Run all tests."""
        print("🧪 Running tests...")
        DependencyManager.ensure_python_dependencies()

        # Run Python tests
        CommandRunner.run(
            ["uv", "run", "pytest", "tests/", "-v"],
            "Running Python tests",
            check=False,
        )

        # Run frontend tests if available
        if FRONTEND_DIR.exists():
            npm_cmd = ToolChecker.get_npm_command()
            if ToolChecker.is_installed(npm_cmd):
                CommandRunner.run(
                    [npm_cmd, "test", "--", "--watchAll=false"],
                    "Running frontend tests",
                    cwd=FRONTEND_DIR,
                    check=False,
                )

    @staticmethod
    def lint() -> None:
        """Run linting and formatting."""
        print("🔍 Linting and formatting code...")
        DependencyManager.ensure_python_dependencies()

        LintingManager.run_python_linting()
        LintingManager.run_frontend_linting()

        print("\n✅ Code linting and formatting completed!")

    @staticmethod
    def deploy() -> None:
        """Deploy frontend to AWS."""
        print("🚀 Deploying to AWS...")
        ServiceManager.deploy_frontend()

    @staticmethod
    def clean() -> None:
        """Clean up development artifacts."""
        print("🧹 Cleaning up...")

        # Remove Python cache files
        patterns = [
            "__pycache__",
            "*.pyc",
            ".pytest_cache",
            ".mypy_cache",
            ".ruff_cache",
        ]
        for pattern in patterns:
            for path in Path().rglob(pattern):
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()

        # Remove frontend build artifacts
        if FRONTEND_DIR.exists():
            build_dir = FRONTEND_DIR / "build"
            if build_dir.exists():
                shutil.rmtree(build_dir)

        print("✅ Cleanup completed!")

    @staticmethod
    def configure() -> None:
        """Configure environment variables and apply to all files."""
        print("🔧 Configuring environment variables...")

        # Check if .env exists
        env_file = Path(".env")
        if not env_file.exists():
            print("📋 Creating .env file from template...")
            example_file = Path(".env.example")
            if example_file.exists():
                shutil.copy2(example_file, env_file)
                print("✅ Created .env file from .env.example")
                print("📝 Please edit .env with your actual AWS values:")
                print("   - AWS_API_GATEWAY_URL")
                print("   - AWS_API_GATEWAY_KEY")
                print("   - AWS_REGION")
                print("   - AWS_S3_BUCKET")
                return
            print("❌ .env.example not found!")
            return

        # Apply configuration to all files
        try:
            result = subprocess.run(
                [sys.executable, "scripts/apply_config.py"],
                check=False,
                capture_output=True,
                text=True,
            )

            if result.returncode == 0:
                print("✅ Configuration applied successfully!")
                if result.stdout:
                    print(result.stdout)
            else:
                print("❌ Configuration failed!")
                if result.stderr:
                    print(result.stderr)

        except Exception as e:
            print(f"❌ Error applying configuration: {e}")

    @staticmethod
    def show_config() -> None:
        """Show current configuration."""
        try:
            result = subprocess.run(
                [sys.executable, "scripts/load_env.py"],
                check=False,
                capture_output=True,
                text=True,
            )

            if result.stdout:
                print(result.stdout)
            if result.stderr:
                print(result.stderr)

        except Exception as e:
            print(f"❌ Error loading configuration: {e}")

    @staticmethod
    def show_help() -> None:
        """Show available commands."""
        print("🛠️  LLM Investing Coach - AWS Serverless Development Scripts")
        print("=" * 65)
        print("Available commands:")
        print("  setup       - Set up development environment")
        print("  configure   - Configure environment variables and apply to files")
        print("  config      - Show current configuration")
        print("  frontend    - Start frontend development server")
        print("  test        - Test API Gateway endpoints")
        print("  test-all    - Run all tests (Python + Frontend)")
        print("  lint        - Run linting and formatting")
        print("  deploy      - Deploy frontend to AWS S3")
        print("  clean       - Clean up development artifacts")
        print("  help        - Show this help message")
        print()
        print("🏗️ Architecture:")
        print("  Frontend:   React TypeScript (localhost:3000)")
        print("  Backend:    AWS Lambda + API Gateway")
        print("  Database:   DynamoDB")
        print("  AI:         AWS Bedrock")
        print()
        print("🔗 API Gateway:")
        print(f"  {API_GATEWAY_URL}")
        print()
        print("🎯 Quick Start:")
        print("  1. uv run scripts/dev.py setup")
        print("  2. uv run scripts/dev.py configure")
        print("  3. uv run scripts/dev.py frontend")
        print("  4. uv run scripts/dev.py test")
        print()
        print("🔧 Configuration:")
        print("  1. Copy .env.example to .env")
        print("  2. Edit .env with your AWS values")
        print("  3. Run 'uv run scripts/dev.py configure'")
        print()
        print("Usage: uv run scripts/dev.py <command>")


def main() -> None:
    """Main entry point."""
    if len(sys.argv) < REQUIRED_ARGS_COUNT:
        DevCommands.show_help()
        return

    command = sys.argv[1].lower()

    # Commands that require uv
    uv_commands = {"setup", "test-all", "lint"}
    if command in uv_commands:
        ToolChecker.ensure_uv_installed()

    commands = {
        "setup": DevCommands.setup,
        "configure": DevCommands.configure,
        "config": DevCommands.show_config,
        "frontend": DevCommands.start_frontend,
        "test": DevCommands.test_apis,
        "test-all": DevCommands.run_tests,
        "lint": DevCommands.lint,
        "deploy": DevCommands.deploy,
        "clean": DevCommands.clean,
        "help": DevCommands.show_help,
    }

    if command in commands:
        try:
            commands[command]()
        except KeyboardInterrupt:
            print("\n🛑 Operation cancelled by user")
        except DevScriptError:
            sys.exit(1)
    else:
        print(f"❌ Unknown command: {command}")
        DevCommands.show_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
