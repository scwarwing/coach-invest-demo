"""
Deployment validation script for Performance Analytics Lambda functions.

This script validates that all Lambda functions are properly deployed and configured
with the correct IAM roles, API Gateway integration, and CloudWatch monitoring.
"""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

import boto3

logger = logging.getLogger(__name__)


class DeploymentValidator:
    """Validates AWS Lambda deployment for Performance Analytics."""

    def __init__(self, region: str = "us-east-1", profile: str | None = None) -> None:
        """Initialize deployment validator."""
        self.region = region
        self.profile = profile

        # Initialize AWS clients
        session = boto3.Session(profile_name=profile) if profile else boto3.Session()
        self.lambda_client = session.client("lambda", region_name=region)
        self.apigateway = session.client("apigateway", region_name=region)
        self.cloudformation = session.client("cloudformation", region_name=region)
        self.iam = session.client("iam", region_name=region)
        self.logs = session.client("logs", region_name=region)
        self.cloudwatch = session.client("cloudwatch", region_name=region)

    def validate_complete_deployment(
        self, environment: str = "dev", project_name: str = "llm-investing-coach"
    ) -> dict[str, Any]:
        """Perform complete deployment validation."""

        logger.info(f"Starting deployment validation for {environment} environment")

        validation_results = {
            "environment": environment,
            "project_name": project_name,
            "validation_time": datetime.now(UTC).isoformat(),
            "overall_status": "unknown",
            "validations": {},
        }

        try:
            # 1. Validate CloudFormation stacks
            stack_validation = self._validate_cloudformation_stacks(
                environment, project_name
            )
            validation_results["validations"]["cloudformation"] = stack_validation

            # 2. Validate Lambda functions
            lambda_validation = self._validate_lambda_functions(
                environment, project_name
            )
            validation_results["validations"]["lambda_functions"] = lambda_validation

            # 3. Validate IAM roles and permissions
            iam_validation = self._validate_iam_configuration(environment, project_name)
            validation_results["validations"]["iam"] = iam_validation

            # 4. Validate API Gateway configuration
            api_validation = self._validate_api_gateway(environment, project_name)
            validation_results["validations"]["api_gateway"] = api_validation

            # 5. Validate CloudWatch logging and monitoring
            monitoring_validation = self._validate_monitoring(environment, project_name)
            validation_results["validations"]["monitoring"] = monitoring_validation

            # 6. Perform end-to-end functional tests
            functional_validation = self._validate_functional_tests(
                environment, project_name
            )
            validation_results["validations"]["functional_tests"] = (
                functional_validation
            )

            # Determine overall status
            all_validations = [
                stack_validation.get("status"),
                lambda_validation.get("status"),
                iam_validation.get("status"),
                api_validation.get("status"),
                monitoring_validation.get("status"),
                functional_validation.get("status"),
            ]

            if all(status == "success" for status in all_validations):
                validation_results["overall_status"] = "success"
            elif any(status == "error" for status in all_validations):
                validation_results["overall_status"] = "error"
            else:
                validation_results["overall_status"] = "warning"

            return validation_results

        except Exception as e:
            logger.error(f"Deployment validation failed: {e!s}", exc_info=True)
            validation_results["overall_status"] = "error"
            validation_results["error"] = str(e)
            return validation_results

    def _validate_cloudformation_stacks(
        self, environment: str, project_name: str
    ) -> dict[str, Any]:
        """Validate CloudFormation stacks are deployed and healthy."""

        try:
            stacks_to_check = [
                f"{project_name}-{environment}-dynamodb",
                f"{project_name}-{environment}-lambda",
            ]

            stack_results = {}

            for stack_name in stacks_to_check:
                try:
                    response = self.cloudformation.describe_stacks(StackName=stack_name)
                    stack = response["Stacks"][0]

                    stack_results[stack_name] = {
                        "status": "success"
                        if stack["StackStatus"]
                        in ["CREATE_COMPLETE", "UPDATE_COMPLETE"]
                        else "error",
                        "stack_status": stack["StackStatus"],
                        "creation_time": stack["CreationTime"].isoformat(),
                        "outputs": {
                            output["OutputKey"]: output["OutputValue"]
                            for output in stack.get("Outputs", [])
                        },
                    }

                except self.cloudformation.exceptions.ClientError as e:
                    if e.response["Error"]["Code"] == "ValidationError":
                        stack_results[stack_name] = {
                            "status": "error",
                            "error": f"Stack {stack_name} not found",
                        }
                    else:
                        raise

            successful_stacks = sum(
                1
                for result in stack_results.values()
                if result.get("status") == "success"
            )

            return {
                "status": "success"
                if successful_stacks == len(stacks_to_check)
                else "error",
                "summary": f"Validated {successful_stacks}/{len(stacks_to_check)} stacks",
                "stacks": stack_results,
            }

        except Exception as e:
            return {
                "status": "error",
                "error": f"CloudFormation validation failed: {e!s}",
            }

    def _validate_lambda_functions(
        self, environment: str, project_name: str
    ) -> dict[str, Any]:
        """Validate Lambda functions are deployed and configured correctly."""

        try:
            expected_functions = [
                f"{project_name}-{environment}-active-weight-analytics",
                f"{project_name}-{environment}-synthetic-portfolio",
                f"{project_name}-{environment}-behavioral-attribution",
                f"{project_name}-{environment}-ai-active-insights",
            ]

            function_results = {}

            for function_name in expected_functions:
                try:
                    # Get function configuration
                    config_response = self.lambda_client.get_function_configuration(
                        FunctionName=function_name
                    )

                    # Get function code info
                    function_response = self.lambda_client.get_function(
                        FunctionName=function_name
                    )

                    # Validate configuration
                    validation_issues = []

                    if config_response["Runtime"] != "python3.11":
                        validation_issues.append(
                            f"Unexpected runtime: {config_response['Runtime']}"
                        )

                    if config_response["Timeout"] < 60:
                        validation_issues.append(
                            f"Timeout too low: {config_response['Timeout']}"
                        )

                    if config_response["MemorySize"] < 512:
                        validation_issues.append(
                            f"Memory too low: {config_response['MemorySize']}"
                        )

                    # Check environment variables
                    env_vars = config_response.get("Environment", {}).get(
                        "Variables", {}
                    )
                    required_env_vars = ["ENVIRONMENT"]

                    for var in required_env_vars:
                        if var not in env_vars:
                            validation_issues.append(
                                f"Missing environment variable: {var}"
                            )

                    function_results[function_name] = {
                        "status": "success" if not validation_issues else "warning",
                        "runtime": config_response["Runtime"],
                        "timeout": config_response["Timeout"],
                        "memory_size": config_response["MemorySize"],
                        "last_modified": config_response["LastModified"],
                        "code_size": function_response["Configuration"]["CodeSize"],
                        "validation_issues": validation_issues,
                    }

                except self.lambda_client.exceptions.ResourceNotFoundException:
                    function_results[function_name] = {
                        "status": "error",
                        "error": f"Function {function_name} not found",
                    }
                except Exception as e:
                    function_results[function_name] = {
                        "status": "error",
                        "error": str(e),
                    }

            successful_functions = sum(
                1
                for result in function_results.values()
                if result.get("status") == "success"
            )

            return {
                "status": "success"
                if successful_functions == len(expected_functions)
                else "error",
                "summary": f"Validated {successful_functions}/{len(expected_functions)} functions",
                "functions": function_results,
            }

        except Exception as e:
            return {"status": "error", "error": f"Lambda validation failed: {e!s}"}

    def _validate_iam_configuration(
        self, environment: str, project_name: str
    ) -> dict[str, Any]:
        """Validate IAM roles and permissions."""

        try:
            role_name = f"{project_name}-{environment}-lambda-execution-role"

            try:
                # Get role
                role_response = self.iam.get_role(RoleName=role_name)
                role = role_response["Role"]

                # Get attached policies
                policies_response = self.iam.list_attached_role_policies(
                    RoleName=role_name
                )
                attached_policies = [
                    policy["PolicyName"]
                    for policy in policies_response["AttachedPolicies"]
                ]

                # Get inline policies
                inline_policies_response = self.iam.list_role_policies(
                    RoleName=role_name
                )
                inline_policies = inline_policies_response["PolicyNames"]

                # Validate required policies
                required_managed_policies = ["AWSLambdaBasicExecutionRole"]
                required_inline_policies = [
                    "DynamoDBAccess",
                    "BedrockAccess",
                    "CloudWatchEnhancedAccess",
                ]

                missing_managed = [
                    policy
                    for policy in required_managed_policies
                    if policy not in attached_policies
                ]
                missing_inline = [
                    policy
                    for policy in required_inline_policies
                    if policy not in inline_policies
                ]

                validation_issues = []
                if missing_managed:
                    validation_issues.append(
                        f"Missing managed policies: {missing_managed}"
                    )
                if missing_inline:
                    validation_issues.append(
                        f"Missing inline policies: {missing_inline}"
                    )

                return {
                    "status": "success" if not validation_issues else "warning",
                    "role_name": role_name,
                    "role_arn": role["Arn"],
                    "attached_policies": attached_policies,
                    "inline_policies": inline_policies,
                    "validation_issues": validation_issues,
                }

            except self.iam.exceptions.NoSuchEntityException:
                return {"status": "error", "error": f"IAM role {role_name} not found"}

        except Exception as e:
            return {"status": "error", "error": f"IAM validation failed: {e!s}"}

    def _validate_api_gateway(
        self, environment: str, project_name: str
    ) -> dict[str, Any]:
        """Validate API Gateway configuration."""

        try:
            api_name = f"{project_name}-{environment}-performance-analytics-api"

            # Find API by name
            apis_response = self.apigateway.get_rest_apis()
            target_api = None

            for api in apis_response["items"]:
                if api["name"] == api_name:
                    target_api = api
                    break

            if not target_api:
                return {"status": "error", "error": f"API Gateway {api_name} not found"}

            api_id = target_api["id"]

            # Get resources
            resources_response = self.apigateway.get_resources(restApiId=api_id)
            resources = resources_response["items"]

            # Expected resources
            expected_paths = [
                "/active-weight",
                "/synthetic-portfolio",
                "/behavioral-attribution",
                "/ai-insights",
            ]
            found_paths = [
                resource.get("pathPart")
                for resource in resources
                if resource.get("pathPart")
            ]

            missing_paths = [
                path.lstrip("/")
                for path in expected_paths
                if path.lstrip("/") not in found_paths
            ]

            # Get deployment
            try:
                deployments_response = self.apigateway.get_deployments(restApiId=api_id)
                deployments = deployments_response["items"]

                # Find deployment for current environment
                current_deployment = None
                for deployment in deployments:
                    try:
                        stage_response = self.apigateway.get_stage(
                            restApiId=api_id, stageName=environment
                        )
                        if stage_response["deploymentId"] == deployment["id"]:
                            current_deployment = deployment
                            break
                    except:
                        continue

                deployment_status = "success" if current_deployment else "warning"

            except Exception:
                deployment_status = "error"
                current_deployment = None

            validation_issues = []
            if missing_paths:
                validation_issues.append(f"Missing API paths: {missing_paths}")
            if not current_deployment:
                validation_issues.append("No active deployment found")

            return {
                "status": "success" if not validation_issues else "warning",
                "api_id": api_id,
                "api_name": api_name,
                "endpoint_url": f"https://{api_id}.execute-api.{self.region}.amazonaws.com/{environment}",
                "found_paths": found_paths,
                "deployment_status": deployment_status,
                "validation_issues": validation_issues,
            }

        except Exception as e:
            return {"status": "error", "error": f"API Gateway validation failed: {e!s}"}

    def _validate_monitoring(
        self, environment: str, project_name: str
    ) -> dict[str, Any]:
        """Validate CloudWatch logging and monitoring."""

        try:
            expected_log_groups = [
                f"/aws/lambda/{project_name}-{environment}-active-weight-analytics",
                f"/aws/lambda/{project_name}-{environment}-synthetic-portfolio",
                f"/aws/lambda/{project_name}-{environment}-behavioral-attribution",
                f"/aws/lambda/{project_name}-{environment}-ai-active-insights",
            ]

            log_group_results = {}

            for log_group_name in expected_log_groups:
                try:
                    response = self.logs.describe_log_groups(
                        logGroupNamePrefix=log_group_name
                    )

                    matching_groups = [
                        group
                        for group in response["logGroups"]
                        if group["logGroupName"] == log_group_name
                    ]

                    if matching_groups:
                        log_group = matching_groups[0]
                        log_group_results[log_group_name] = {
                            "status": "success",
                            "retention_days": log_group.get(
                                "retentionInDays", "Never expire"
                            ),
                            "creation_time": log_group["creationTime"],
                            "stored_bytes": log_group.get("storedBytes", 0),
                        }
                    else:
                        log_group_results[log_group_name] = {
                            "status": "warning",
                            "error": "Log group not found (may be created on first invocation)",
                        }

                except Exception as e:
                    log_group_results[log_group_name] = {
                        "status": "error",
                        "error": str(e),
                    }

            # Check for CloudWatch alarms
            try:
                alarms_response = self.cloudwatch.describe_alarms(
                    AlarmNamePrefix=f"{project_name}-{environment}"
                )
                alarms = alarms_response["MetricAlarms"]

                alarm_results = {
                    "count": len(alarms),
                    "alarms": [
                        {
                            "name": alarm["AlarmName"],
                            "state": alarm["StateValue"],
                            "metric": alarm["MetricName"],
                        }
                        for alarm in alarms
                    ],
                }

            except Exception as e:
                alarm_results = {"status": "error", "error": str(e)}

            successful_log_groups = sum(
                1
                for result in log_group_results.values()
                if result.get("status") == "success"
            )

            return {
                "status": "success"
                if successful_log_groups >= len(expected_log_groups) * 0.5
                else "warning",
                "summary": f"Found {successful_log_groups}/{len(expected_log_groups)} log groups",
                "log_groups": log_group_results,
                "alarms": alarm_results,
            }

        except Exception as e:
            return {"status": "error", "error": f"Monitoring validation failed: {e!s}"}

    def _validate_functional_tests(
        self, environment: str, project_name: str
    ) -> dict[str, Any]:
        """Perform functional tests on deployed Lambda functions."""

        try:
            functions_to_test = [
                f"{project_name}-{environment}-active-weight-analytics",
                f"{project_name}-{environment}-synthetic-portfolio",
                f"{project_name}-{environment}-behavioral-attribution",
                f"{project_name}-{environment}-ai-active-insights",
            ]

            test_results = {}

            for function_name in functions_to_test:
                try:
                    # Test with minimal valid payload
                    test_payload = {
                        "action": "health_check",
                        "portfolio_id": "test-portfolio",
                        "user_id": "test-user",
                    }

                    start_time = datetime.now(UTC)
                    response = self.lambda_client.invoke(
                        FunctionName=function_name,
                        InvocationType="RequestResponse",
                        Payload=json.dumps(test_payload),
                    )
                    end_time = datetime.now(UTC)

                    duration = (
                        end_time - start_time
                    ).total_seconds() * 1000  # milliseconds

                    # Parse response
                    payload = json.loads(response["Payload"].read())

                    test_results[function_name] = {
                        "status": "success"
                        if response["StatusCode"] == 200
                        else "error",
                        "status_code": response["StatusCode"],
                        "duration_ms": duration,
                        "response_payload": payload,
                    }

                except Exception as e:
                    test_results[function_name] = {"status": "error", "error": str(e)}

            successful_tests = sum(
                1
                for result in test_results.values()
                if result.get("status") == "success"
            )

            return {
                "status": "success"
                if successful_tests == len(functions_to_test)
                else "error",
                "summary": f"Passed {successful_tests}/{len(functions_to_test)} functional tests",
                "tests": test_results,
            }

        except Exception as e:
            return {"status": "error", "error": f"Functional testing failed: {e!s}"}


def main() -> None:
    """Main function for CLI usage."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Validate Performance Analytics deployment"
    )
    parser.add_argument("--environment", default="dev", help="Environment to validate")
    parser.add_argument(
        "--project-name", default="llm-investing-coach", help="Project name"
    )
    parser.add_argument("--region", default="us-east-1", help="AWS region")
    parser.add_argument("--profile", help="AWS profile")
    parser.add_argument("--output-file", help="Output validation results to file")
    parser.add_argument("--verbose", action="store_true", help="Verbose logging")

    args = parser.parse_args()

    # Setup logging
    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=level)

    # Validate deployment
    validator = DeploymentValidator(region=args.region, profile=args.profile)
    results = validator.validate_complete_deployment(
        environment=args.environment, project_name=args.project_name
    )

    # Output results
    output = json.dumps(results, indent=2)

    if args.output_file:
        with open(args.output_file, "w") as f:
            f.write(output)
    else:
        pass

    # Exit with appropriate code
    if results["overall_status"] == "success":
        sys.exit(0)
    elif results["overall_status"] == "warning":
        sys.exit(1)
    else:
        sys.exit(2)


if __name__ == "__main__":
    main()
