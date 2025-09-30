#!/usr/bin/env python3
"""
Deploy actual Lambda function code to AWS.
"""

import argparse
import logging
import os
import sys
import tempfile
import zipfile
from pathlib import Path

import boto3
from dotenv import load_dotenv

sys.path.append("../../../")
load_dotenv()


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def package_lambda_function(function_file: Path) -> bytes:
    """Package Lambda function code into a zip file."""

    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as temp_zip:
        with zipfile.ZipFile(temp_zip.name, "w", zipfile.ZIP_DEFLATED) as zip_file:
            # Add the main function file
            zip_file.write(function_file, function_file.name)

            # Note: Shared code is now provided via Lambda layers
            # No need to include additional files in the deployment package

    with open(temp_zip.name, "rb") as f:
        zip_content = f.read()

    os.unlink(temp_zip.name)
    return zip_content


def function_exists(lambda_client, function_name: str) -> bool:
    """Check if a Lambda function exists."""
    try:
        lambda_client.get_function(FunctionName=function_name)
        return True
    except lambda_client.exceptions.ResourceNotFoundException:
        return False
    except Exception as e:
        logger.warning(f"Error checking function {function_name}: {e!s}")
        return False


def create_lambda_function(
    lambda_client, function_info: dict, zip_content: bytes
) -> dict:
    """Create a new Lambda function."""

    aws_function_name = function_info["aws_name"]
    runtime = function_info["runtime"]
    layers = function_info.get("layers", [])

    logger.info(f"Creating new Lambda function: {aws_function_name}")

    create_params = {
        "FunctionName": aws_function_name,
        "Runtime": runtime,
        "Role": f"arn:aws:iam::{os.environ.get('AWS_ACCOUNT_ID', 'YOUR_ACCOUNT_ID')}:role/llm-investing-coach-dev-lambda-execution-role",
        "Handler": f"{function_info['file'].replace('.py', '')}.lambda_handler",
        "Code": {"ZipFile": zip_content},
        "Description": f"Auto-created Lambda function for {function_info['file']}",
        "Timeout": 300,  # 5 minutes
        "MemorySize": 1024,  # 1GB
        "Publish": True,
    }

    # Add layers if specified
    if layers:
        create_params["Layers"] = layers
        logger.info(f"Attaching layers: {layers}")

    response = lambda_client.create_function(**create_params)

    # Wait for function to be active
    waiter = lambda_client.get_waiter("function_active")
    waiter.wait(FunctionName=aws_function_name)

    return response


def get_all_functions():
    """Get all available function configurations."""
    return [
        {
            "file": "market_data_service.py",
            "aws_name": "llm-investing-coach-dev-market-data-service",
            "runtime": "python3.11",
            "layers": [
                f"arn:aws:lambda:{os.environ.get('AWS_REGION', 'us-east-1')}:{os.environ.get('AWS_ACCOUNT_ID', 'YOUR_ACCOUNT_ID')}:layer:performance-analytics-shared:125"
            ],
        },
        {
            "file": "yfinance_service.py",
            "aws_name": "llm-investing-coach-dev-yfinance-service",
            "runtime": "python3.13",
            "layers": [
                f"arn:aws:lambda:{os.environ.get('AWS_REGION', 'us-east-1')}:{os.environ.get('AWS_ACCOUNT_ID', 'YOUR_ACCOUNT_ID')}:layer:yfinance-custom-layer-yfin-only:1"
            ],
        },
        {
            "file": "position_pipeline_handler.py",
            "aws_name": "llm-investing-coach-dev-position-pipeline",
            "runtime": "python3.13",
            "timeout": 900,  # 15 minutes
            "memory_size": 5125,  # 5GB
            "layers": [
                f"arn:aws:lambda:{os.environ.get('AWS_REGION', 'us-east-1')}:{os.environ.get('AWS_ACCOUNT_ID', 'YOUR_ACCOUNT_ID')}:layer:performance-analytics-shared:125"
            ],
        },
        {
            "file": "portfolio_pipeline_handler.py",
            "aws_name": "llm-investing-coach-dev-portfolio-pipeline",
            "runtime": "python3.13",
            "layers": [
                f"arn:aws:lambda:{os.environ.get('AWS_REGION', 'us-east-1')}:{os.environ.get('AWS_ACCOUNT_ID', 'YOUR_ACCOUNT_ID')}:layer:performance-analytics-shared:125"
            ],
        },
        {
            "file": "synthetic_portfolio_pipeline_handler.py",
            "aws_name": "llm-investing-coach-dev-synthetic-portfolio-pipeline",
            "runtime": "python3.13",
            "layers": [
                f"arn:aws:lambda:{os.environ.get('AWS_REGION', 'us-east-1')}:{os.environ.get('AWS_ACCOUNT_ID', 'YOUR_ACCOUNT_ID')}:layer:performance-analytics-shared:125"
            ],
        },
        {
            "file": "demo_pipeline_handler.py",
            "aws_name": "llm-investing-coach-dev-demo-pipeline",
            "runtime": "python3.13",
            "timeout": 900,  # 15 minutes
            "memory_size": 5125,  # 5GB
            "layers": [
                f"arn:aws:lambda:{os.environ.get('AWS_REGION', 'us-east-1')}:{os.environ.get('AWS_ACCOUNT_ID', 'YOUR_ACCOUNT_ID')}:layer:performance-analytics-shared:125"
            ],
        },
        {
            "file": "portfolio_commentary_handler.py",
            "aws_name": "llm-investing-coach-dev-portfolio-commentary",
            "runtime": "python3.11",
            "timeout": 300,  # 5 minutes
            "memory_size": 1024,  # 1GB
            "layers": [
                f"arn:aws:lambda:{os.environ.get('AWS_REGION', 'us-east-1')}:{os.environ.get('AWS_ACCOUNT_ID', 'YOUR_ACCOUNT_ID')}:layer:performance-analytics-shared:125"
            ],
        },
    ]


def deploy_lambda_code(selected_functions=None):
    """Deploy Lambda function code to AWS.

    Args:
        selected_functions: List of function files to deploy. If None, deploy all.
    """

    # Validate AWS Account ID is set
    aws_account_id = os.environ.get("AWS_ACCOUNT_ID")
    if not aws_account_id or aws_account_id == "YOUR_ACCOUNT_ID":
        logger.error("❌ AWS_ACCOUNT_ID environment variable not set!")
        logger.error("   Please set your AWS Account ID:")
        logger.error("   export AWS_ACCOUNT_ID=125456789012")
        logger.error("   Or copy .env.example to .env and fill in your values")
        return False

    logger.info(f"Using AWS Account ID: {aws_account_id}")
    logger.info(f"Using AWS Region: {os.environ.get('AWS_REGION', 'us-east-1')}")

    # Initialize AWS client
    lambda_client = boto3.client("lambda")

    # Get all available functions
    all_functions = get_all_functions()

    # Filter functions based on selection
    if selected_functions:
        functions = []
        available_files = [f["file"] for f in all_functions]

        for selected in selected_functions:
            # Handle both with and without .py extension
            if not selected.endswith(".py"):
                selected = f"{selected}.py"

            if selected in available_files:
                function_config = next(
                    f for f in all_functions if f["file"] == selected
                )
                functions.append(function_config)
                logger.info(f"✅ Selected function: {selected}")
            else:
                logger.warning(f"❌ Function not found: {selected}")
                logger.info(f"Available functions: {', '.join(available_files)}")

        if not functions:
            logger.error("No valid functions selected for deployment")
            return False
    else:
        functions = all_functions
        logger.info("Deploying all functions")

    lambda_functions_dir = Path(__file__).resolve().parent.parent / "lambda_functions"
    logger.info(f"Trying alternative path: {lambda_functions_dir}")

    results = {}

    for function_info in functions:
        function_file = lambda_functions_dir / function_info["file"]
        aws_function_name = function_info["aws_name"]

        logger.info(f"Deploying {function_info['file']} to {aws_function_name}...")

        try:
            if not function_file.exists():
                logger.error(f"❌ Function file not found: {function_file}")
                results[function_info["file"]] = {
                    "status": "error",
                    "error": "Function file not found",
                }
                continue

            # Package the function
            zip_content = package_lambda_function(function_file)

            # Check if function exists
            if function_exists(lambda_client, aws_function_name):
                logger.info(f"Function {aws_function_name} exists, updating...")

                # Update function code
                response = lambda_client.update_function_code(
                    FunctionName=aws_function_name, ZipFile=zip_content
                )

                # Wait for update to complete
                waiter = lambda_client.get_waiter("function_updated")
                waiter.wait(FunctionName=aws_function_name)

                # Update runtime to Python 3.13
                logger.info(
                    f"Updating runtime to {function_info['runtime']} for {aws_function_name}..."
                )

                config_update = {
                    "FunctionName": aws_function_name,
                    "Runtime": function_info["runtime"],
                }

                # Add timeout if specified
                if "timeout" in function_info:
                    config_update["Timeout"] = function_info["timeout"]
                    logger.info(
                        f"Setting timeout to {function_info['timeout']} seconds"
                    )

                # Add memory size if specified
                if "memory_size" in function_info:
                    config_update["MemorySize"] = function_info["memory_size"]
                    logger.info(
                        f"Setting memory size to {function_info['memory_size']} MB"
                    )

                # Add layers if specified
                if function_info["layers"]:
                    config_update["Layers"] = function_info["layers"]
                    logger.info(f"Attaching layers: {function_info['layers']}")

                lambda_client.update_function_configuration(**config_update)

                # Wait for configuration update to complete
                waiter = lambda_client.get_waiter("function_updated")
                waiter.wait(FunctionName=aws_function_name)

            else:
                logger.info(f"Function {aws_function_name} does not exist, creating...")

                # Create new function
                response = create_lambda_function(
                    lambda_client, function_info, zip_content
                )

            logger.info(f"✅ Successfully deployed {function_info['file']}")

            results[function_info["file"]] = {
                "status": "success",
                "function_arn": response.get("FunctionArn"),
                "last_modified": response.get("LastModified"),
                "code_size": response.get("CodeSize"),
            }

        except Exception as e:
            logger.exception(f"❌ Failed to deploy {function_info['file']}: {e!s}")
            results[function_info["file"]] = {"status": "error", "error": str(e)}

    # Summary
    successful = sum(1 for r in results.values() if r.get("status") == "success")
    total = len(results)

    logger.info(
        f"\n📊 Deployment Summary: {successful}/{total} functions deployed successfully"
    )

    for func_name, result in results.items():
        if result.get("status") == "success":
            logger.info(f"  ✅ {func_name}")
        else:
            logger.error(f"  ❌ {func_name}: {result.get('error')}")

    return successful == total


def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Deploy Lambda function code to AWS",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Deploy all functions
  uv run deploy_lambda_code.py

  # Deploy specific function
  uv run deploy_lambda_code.py --functions market_data_service

  # Deploy multiple functions
  uv run deploy_lambda_code.py --functions market_data_service active_weight_analytics

  # Deploy with .py extension (also works)
  uv run deploy_lambda_code.py --functions market_data_service.py

Available functions:
  - portfolio_pipeline_handler
  - synthetic_portfolio_pipeline_handler
  - demo_pipeline_handler
  - market_data_service
  - position_pipeline_handler
  - portfolio_commentary_handler
        """,
    )

    parser.add_argument(
        "--functions",
        "-f",
        nargs="+",
        help="List of function names to deploy (without .py extension)",
        metavar="FUNCTION",
    )

    parser.add_argument(
        "--list",
        "-l",
        action="store_true",
        help="List all available functions and exit",
    )

    return parser.parse_args()


def list_available_functions() -> None:
    """List all available functions."""
    functions = get_all_functions()

    logger.info("=" * 60)
    logger.info("AVAILABLE LAMBDA FUNCTIONS")
    logger.info("=" * 60)

    for i, func in enumerate(functions, 1):
        file_name = func["file"].replace(".py", "")
        aws_name = func["aws_name"]
        runtime = func["runtime"]
        layers = len(func["layers"])

        logger.info(f"{i}. {file_name}")
        logger.info(f"   AWS Name: {aws_name}")
        logger.info(f"   Runtime: {runtime}")
        logger.info(f"   Layers: {layers} attached")

        if func["layers"]:
            for layer in func["layers"]:
                logger.info(f"     - {layer}")

        logger.info("")


def main() -> int:
    """Main function."""
    args = parse_arguments()

    # Handle list command
    if args.list:
        list_available_functions()
        return 0

    # Determine which functions to deploy
    selected_functions = args.functions if args.functions else None

    if selected_functions:
        logger.info("=" * 60)
        logger.info(
            f"DEPLOYING SELECTED LAMBDA FUNCTIONS: {', '.join(selected_functions)}"
        )
        logger.info("=" * 60)
    else:
        logger.info("=" * 60)
        logger.info("DEPLOYING ALL LAMBDA FUNCTIONS")
        logger.info("=" * 60)

    success = deploy_lambda_code(selected_functions)

    if success:
        if selected_functions:
            logger.info("🎉 Selected Lambda functions deployed successfully!")
        else:
            logger.info("🎉 All Lambda functions deployed successfully!")
        return 0
    logger.error("❌ Some Lambda function deployments failed!")
    return 1


if __name__ == "__main__":
    sys.exit(main())
