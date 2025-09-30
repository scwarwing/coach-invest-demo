#!/usr/bin/env python3
"""
Deploy CloudFormation templates for the LLM Investing Coach project.
"""

import argparse
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError


def deploy_stack(
    template_file: str,
    stack_name: str,
    parameters: dict | None = None,
    capabilities: list | None = None,
    region: str = "us-east-1",
) -> bool:
    """
    Deploy a CloudFormation stack.

    Args:
        template_file: Path to CloudFormation template
        stack_name: Name of the stack
        parameters: Stack parameters
        capabilities: Required capabilities
        region: AWS region

    Returns:
        True if successful, False otherwise
    """
    try:
        cf_client = boto3.client("cloudformation", region_name=region)

        # Read template
        with Path(template_file).open() as f:
            template_body = f.read()

        # Prepare parameters
        cf_parameters = []
        if parameters:
            for key, value in parameters.items():
                cf_parameters.append({"ParameterKey": key, "ParameterValue": value})

        # Check if stack exists
        try:
            cf_client.describe_stacks(StackName=stack_name)
            stack_exists = True
        except ClientError as e:
            if "does not exist" in str(e):
                stack_exists = False
            else:
                raise

        # Deploy stack
        deploy_params = {
            "StackName": stack_name,
            "TemplateBody": template_body,
            "Parameters": cf_parameters,
        }

        if capabilities:
            deploy_params["Capabilities"] = capabilities

        if stack_exists:
            print(f"Updating existing stack: {stack_name}")
            response = cf_client.update_stack(**deploy_params)
            waiter = cf_client.get_waiter("stack_update_complete")
        else:
            print(f"Creating new stack: {stack_name}")
            response = cf_client.create_stack(**deploy_params)
            waiter = cf_client.get_waiter("stack_create_complete")

        print(f"Stack operation initiated: {response['StackId']}")
        print("Waiting for stack operation to complete...")

        waiter.wait(StackName=stack_name)

        # Get stack outputs
        stack_info = cf_client.describe_stacks(StackName=stack_name)
        stack = stack_info["Stacks"][0]

        print(f"✅ Stack {stack_name} deployed successfully!")
        print(f"Status: {stack['StackStatus']}")

        if "Outputs" in stack:
            print("\nStack Outputs:")
            for output in stack["Outputs"]:
                print(f"  {output['OutputKey']}: {output['OutputValue']}")

        return True

    except ClientError as e:
        if "No updates are to be performed" in str(e):
            print(f"✅ Stack {stack_name} is already up to date")
            return True
        print(f"❌ CloudFormation error: {e}")
        return False
    except Exception as e:
        print(f"❌ Deployment error: {e}")
        return False


def main() -> None:
    """Main deployment function."""
    parser = argparse.ArgumentParser(description="Deploy CloudFormation templates")
    parser.add_argument(
        "--template", required=True, help="CloudFormation template file"
    )
    parser.add_argument("--stack-name", required=True, help="Stack name")
    parser.add_argument(
        "--environment", default="dev", help="Environment (dev, staging, prod)"
    )
    parser.add_argument(
        "--project-name", default="llm-investing-coach", help="Project name"
    )
    parser.add_argument("--region", default="us-east-1", help="AWS region")

    args = parser.parse_args()

    # Validate template file exists
    template_path = Path(args.template)
    if not template_path.exists():
        print(f"❌ Template file not found: {template_path}")
        sys.exit(1)

    # Prepare parameters
    parameters = {
        "Environment": args.environment,
        "ProjectName": args.project_name,
    }

    # Deploy stack
    success = deploy_stack(
        template_file=str(template_path),
        stack_name=args.stack_name,
        parameters=parameters,
        capabilities=["CAPABILITY_IAM", "CAPABILITY_NAMED_IAM"],
        region=args.region,
    )

    if not success:
        sys.exit(1)

    print("\n🎉 Deployment completed successfully!")


if __name__ == "__main__":
    main()
