#!/usr/bin/env python3
"""
Deploy API Gateway for LLM Investing Coach Lambda Functions.
"""

import logging
import os
import sys
from pathlib import Path

import boto3

# Set up logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
logger = logging.getLogger(__name__)


def deploy_api_gateway() -> bool | None:
    """Deploy API Gateway using CloudFormation."""

    # Get environment variables
    account_id = os.environ.get("AWS_ACCOUNT_ID", "186165464766")
    region = os.environ.get("AWS_REGION", "us-east-1")
    environment = os.environ.get("ENVIRONMENT", "dev")

    logger.info("=" * 60)
    logger.info("DEPLOYING API GATEWAY FOR LLM INVESTING COACH")
    logger.info("=" * 60)
    logger.info(f"Account ID: {account_id}")
    logger.info(f"Region: {region}")
    logger.info(f"Environment: {environment}")

    # Initialize CloudFormation client
    cf_client = boto3.client("cloudformation", region_name=region)

    # Get the CloudFormation template path
    template_path = (
        Path(__file__).resolve().parent.parent / "cloudformation" / "api-gateway.yaml"
    )

    if not template_path.exists():
        logger.error(f"❌ CloudFormation template not found: {template_path}")
        return False

    # Read the template
    with open(template_path) as f:
        template_body = f.read()

    stack_name = f"llm-investing-coach-{environment}-api-gateway"

    # Parameters for the stack
    parameters = [
        {"ParameterKey": "Environment", "ParameterValue": environment},
        {"ParameterKey": "AccountId", "ParameterValue": account_id},
    ]

    try:
        # Check if stack exists
        try:
            cf_client.describe_stacks(StackName=stack_name)
            stack_exists = True
            logger.info(f"Stack {stack_name} exists, updating...")
        except cf_client.exceptions.ClientError as e:
            if "does not exist" in str(e):
                stack_exists = False
                logger.info(f"Stack {stack_name} does not exist, creating...")
            else:
                raise

        # Create or update stack
        if stack_exists:
            response = cf_client.update_stack(
                StackName=stack_name,
                TemplateBody=template_body,
                Parameters=parameters,
                Capabilities=["CAPABILITY_IAM"],
            )
            operation = "UPDATE"
        else:
            response = cf_client.create_stack(
                StackName=stack_name,
                TemplateBody=template_body,
                Parameters=parameters,
                Capabilities=["CAPABILITY_IAM"],
            )
            operation = "CREATE"

        logger.info(f"✅ Stack {operation} initiated: {response['StackId']}")

        # Wait for stack operation to complete
        logger.info("⏳ Waiting for stack operation to complete...")

        if stack_exists:
            waiter = cf_client.get_waiter("stack_update_complete")
        else:
            waiter = cf_client.get_waiter("stack_create_complete")

        try:
            waiter.wait(
                StackName=stack_name,
                WaiterConfig={
                    "Delay": 10,
                    "MaxAttempts": 60,  # 10 minutes max
                },
            )
            logger.info(f"✅ Stack {operation.lower()} completed successfully!")

        except Exception as e:
            logger.exception(f"❌ Stack {operation.lower()} failed: {e}")

            # Get stack events for debugging
            events = cf_client.describe_stack_events(StackName=stack_name)
            logger.exception("Recent stack events:")
            for event in events["StackEvents"][:5]:
                status = event.get("ResourceStatus", "N/A")
                reason = event.get("ResourceStatusReason", "N/A")
                resource = event.get("LogicalResourceId", "N/A")
                logger.exception(f"  {resource}: {status} - {reason}")

            return False

        # Get stack outputs
        stack_info = cf_client.describe_stacks(StackName=stack_name)
        outputs = stack_info["Stacks"][0].get("Outputs", [])

        logger.info("🎉 API Gateway deployed successfully!")
        logger.info("=" * 60)
        logger.info("API ENDPOINTS:")
        logger.info("=" * 60)

        for output in outputs:
            key = output["OutputKey"]
            value = output["OutputValue"]
            description = output.get("Description", "")

            if "Endpoint" in key or "Url" in key:
                logger.info(f"🔗 {description}")
                logger.info(f"   {value}")
                logger.info("")

        # Test the health endpoint
        logger.info("🔍 Testing API Gateway endpoints...")
        test_api_endpoints(outputs)

        return True

    except Exception as e:
        logger.exception(f"❌ Failed to deploy API Gateway: {e}")
        return False


def test_api_endpoints(outputs) -> None:
    """Test the deployed API endpoints."""

    import requests

    # Find the health endpoint
    health_endpoint = None
    for output in outputs:
        if output["OutputKey"] == "HealthEndpoint":
            health_endpoint = output["OutputValue"]
            break

    if health_endpoint:
        try:
            logger.info(f"Testing health endpoint: {health_endpoint}")

            # Test GET request
            response = requests.get(health_endpoint, timeout=30)

            if response.status_code == 200:
                logger.info("✅ Health endpoint is working!")
                logger.info(f"   Response: {response.json()}")
            else:
                logger.warning(
                    f"⚠️  Health endpoint returned status {response.status_code}"
                )
                logger.warning(f"   Response: {response.text}")

        except requests.exceptions.RequestException as e:
            logger.warning(f"⚠️  Could not test health endpoint: {e}")
            logger.info(
                "   This is normal immediately after deployment - API Gateway may need a few minutes to be fully ready"
            )

    logger.info("🎯 API Gateway deployment complete!")
    logger.info("   You can now call Lambda functions via HTTP API!")


def main() -> int:
    """Main function."""
    success = deploy_api_gateway()
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
