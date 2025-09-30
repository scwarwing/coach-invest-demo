"""
Build script for creating AWS Lambda layer with shared domain package.

This script builds the shared domain package and creates a Lambda layer
with proper directory structure and dependencies.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


class LambdaLayerBuilder:
    """Builder for AWS Lambda layer with shared domain package."""

    def __init__(
        self, source_dir: str | None = None, output_dir: str | None = None
    ) -> None:
        """
        Initialize the layer builder.

        Args:
            source_dir: Source directory (defaults to current directory)
            output_dir: Output directory for layer zip (defaults to current directory)
        """
        self.source_dir = Path(source_dir or os.getcwd())
        self.output_dir = Path(output_dir or os.getcwd())
        self.layer_name = "performance-analytics-shared"

    def clean_build_artifacts(self) -> None:
        """Clean existing build artifacts."""

        # Remove build directories
        for build_dir in ["build", "dist", "*.egg-info"]:
            build_path = self.source_dir / build_dir
            if build_path.exists():
                if build_path.is_dir():
                    shutil.rmtree(build_path)
                else:
                    build_path.unlink()

        # Remove __pycache__ directories
        for pycache_dir in self.source_dir.rglob("__pycache__"):
            shutil.rmtree(pycache_dir)

    def install_dependencies(self, layer_dir: Path) -> None:
        """
        Install dependencies to layer directory.

        Args:
            layer_dir: Layer directory path
        """

        # Look for requirements.txt in backend/shared directory
        requirements_file = self.source_dir / "backend" / "shared" / "requirements.txt"
        if not requirements_file.exists():
            # Fallback to root directory
            requirements_file = self.source_dir / "requirements.txt"
            if not requirements_file.exists():
                return

        # Create python directory for Lambda layer
        python_dir = layer_dir / "python"
        python_dir.mkdir(parents=True, exist_ok=True)

        # Install dependencies using uv (will handle platform compatibility)
        cmd = [
            "uv",
            "pip",
            "install",
            "-r",
            str(requirements_file),
            "--target",
            str(python_dir),
            "--upgrade",
        ]

        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError:
            raise

    def copy_source_code(self, layer_dir: Path) -> None:
        """
        Copy source code to layer directory.

        Args:
            layer_dir: Layer directory path
        """

        python_dir = layer_dir / "python"
        python_dir.mkdir(parents=True, exist_ok=True)

        # Copy only the backend/shared package (not the entire source directory)
        shared_source = self.source_dir / "backend" / "shared"
        shared_dest = python_dir / "shared"

        if not shared_source.exists():
            msg = f"Shared source directory not found: {shared_source}"
            raise FileNotFoundError(msg)

        # Copy shared package with proper ignore patterns
        shutil.copytree(
            shared_source,
            shared_dest,
            ignore=shutil.ignore_patterns(
                "*.pyc",
                "__pycache__",
                "*.egg-info",
                "build",
                "dist",
                "*.zip",
                "*.tar.gz",
                ".git*",
                "tests",
                "test_*",
                "*.log",
                "*.tmp",
                ".DS_Store",
                "Thumbs.db",
                "lambda_layer",
                "requirements.txt",  # Don't copy the layer build files
            ),
        )

    def cleanup_layer_files(self, layer_dir: Path) -> None:
        """Remove unnecessary files to reduce layer size."""

        python_dir = layer_dir / "python"

        # Patterns of files/directories to remove
        cleanup_patterns = [
            "**/__pycache__",
            "**/*.pyc",
            "**/*.pyo",
            "**/tests",
            "**/test_*",
            "**/*.dist-info",
            "**/*.egg-info",
            "**/docs",
            "**/examples",
            "**/benchmarks",
            "**/.git*",
            "**/numpy/tests",
            "**/pandas/tests",
            "**/scipy/tests",
            "**/matplotlib/tests",
        ]

        removed_count = 0
        for pattern in cleanup_patterns:
            for path in python_dir.glob(pattern):
                if path.exists():
                    if path.is_dir():
                        shutil.rmtree(path)
                    else:
                        path.unlink()
                    removed_count += 1

    def create_layer_zip(self, layer_dir: Path) -> Path:
        """
        Create Lambda layer zip file.

        Args:
            layer_dir: Layer directory path

        Returns:
            Path to created zip file
        """

        # Clean up unnecessary files first
        self.cleanup_layer_files(layer_dir)

        zip_path = self.output_dir / f"{self.layer_name}.zip"

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
            for root, _dirs, files in os.walk(layer_dir):
                for file in files:
                    file_path = Path(root) / file
                    arc_name = file_path.relative_to(layer_dir)
                    zipf.write(file_path, arc_name)

        return zip_path

    def validate_layer_structure(self, layer_dir: Path) -> None:
        """
        Validate layer directory structure.

        Args:
            layer_dir: Layer directory path
        """

        python_dir = layer_dir / "python"
        if not python_dir.exists():
            msg = "Missing python directory in layer"
            raise ValueError(msg)

        shared_dir = python_dir / "shared"
        if not shared_dir.exists():
            msg = "Missing shared package in layer"
            raise ValueError(msg)

        # Check for required modules
        required_modules = [
            "domain/__init__.py",
            "services/__init__.py",
            "utils/__init__.py",
        ]

        for module in required_modules:
            module_path = shared_dir / module
            if not module_path.exists():
                msg = f"Missing required module: {module}"
                raise ValueError(msg)

    def build_layer(self) -> Path:
        """
        Build the complete Lambda layer.

        Returns:
            Path to created layer zip file
        """

        # Clean existing artifacts
        self.clean_build_artifacts()

        # Create temporary directory for layer
        with tempfile.TemporaryDirectory() as temp_dir:
            layer_dir = Path(temp_dir) / "layer"
            layer_dir.mkdir()

            # Install dependencies
            self.install_dependencies(layer_dir)

            # Copy source code
            self.copy_source_code(layer_dir)

            # Validate structure
            self.validate_layer_structure(layer_dir)

            # Create zip file
            return self.create_layer_zip(layer_dir)

    def get_layer_info(self) -> dict:
        """
        Get layer information for deployment.

        Returns:
            Dictionary with layer information
        """
        return {
            "layer_name": self.layer_name,
            "description": "Shared domain package for Performance Analytics Lambda functions",
            "compatible_runtimes": ["python3.13"],
            "license_info": "MIT",
        }


def main() -> None:
    """Main function for building Lambda layer."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Build AWS Lambda layer for shared domain package"
    )
    parser.add_argument(
        "--source-dir", help="Source directory (default: current directory)"
    )
    parser.add_argument(
        "--output-dir", help="Output directory (default: current directory)"
    )
    parser.add_argument(
        "--clean-only", action="store_true", help="Only clean build artifacts"
    )

    args = parser.parse_args()

    builder = LambdaLayerBuilder(args.source_dir, args.output_dir)

    if args.clean_only:
        builder.clean_build_artifacts()
        return

    try:
        builder.build_layer()

    except Exception:
        sys.exit(1)


if __name__ == "__main__":
    main()
