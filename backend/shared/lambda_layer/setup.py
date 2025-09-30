"""
Setup configuration for shared domain package Lambda layer.

This package contains lightweight domain models, services, and utilities
optimized for AWS Lambda environment.
"""

from setuptools import find_packages, setup

# Read requirements from requirements.txt
with open("requirements.txt", encoding="utf-8") as fh:
    requirements = [
        line.strip() for line in fh if line.strip() and not line.startswith("#")
    ]

setup(
    name="performance-analytics-shared",
    version="1.0.0",
    description="Shared domain package for Performance Analytics Lambda functions",
    long_description="Lightweight domain models, services, and utilities optimized for AWS Lambda environment",
    author="Performance Analytics Team",
    packages=find_packages(),
    python_requires=">=3.11",
    install_requires=requirements,
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
    package_data={
        "": ["*.txt", "*.md"],
    },
    include_package_data=True,
)
