"""
AWS service integration utilities for Lambda functions.

Provides utilities for integrating with various AWS services from Lambda functions.
"""

import json
import os
from datetime import UTC, datetime
from typing import Any

import boto3
from botocore.exceptions import ClientError

from backend.shared.utils.error_handling import LambdaError
from backend.shared.utils.logging_utils import LambdaLogger


class AWSServiceIntegrator:
    """
    Utility class for AWS service integration in Lambda functions.
    """

    def __init__(self, region: str | None = None, logger: LambdaLogger = None) -> None:
        """
        Initialize AWS service integrator.

        Args:
            region: AWS region (defaults to environment variable)
            logger: Logger instance (optional)
        """
        self.region = region or os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
        self.logger = logger or LambdaLogger("aws-integrator")

        # Initialize clients
        self.dynamodb = boto3.resource("dynamodb", region_name=self.region)
        self.lambda_client = boto3.client("lambda", region_name=self.region)
        self.bedrock_client = boto3.client("bedrock-runtime", region_name=self.region)
        self.cloudwatch = boto3.client("cloudwatch", region_name=self.region)

    def invoke_lambda_function(
        self,
        function_name: str,
        payload: dict[str, Any],
        invocation_type: str = "RequestResponse",
    ) -> dict[str, Any]:
        """
        Invoke another Lambda function.

        Args:
            function_name: Name of the Lambda function to invoke
            payload: Payload to send to the function
            invocation_type: Invocation type ('RequestResponse' or 'Event')

        Returns:
            Function response

        Raises:
            LambdaError: If invocation fails
        """
        try:
            self.logger.info("Invoking Lambda function: %s", function_name)

            response = self.lambda_client.invoke(
                FunctionName=function_name,
                InvocationType=invocation_type,
                Payload=json.dumps(payload),
            )

            if invocation_type == "RequestResponse":
                response_payload = json.loads(response["Payload"].read())

                # Check for function errors
                if response.get("FunctionError"):
                    error_message = response_payload.get(
                        "errorMessage", "Unknown error"
                    )
                    msg = f"Lambda function error: {error_message}"
                    raise LambdaError(msg) from None

                self.logger.info(
                    "Lambda function %s invoked successfully", function_name
                )
                return response_payload
            # Asynchronous invocation
            self.logger.info("Lambda function %s invoked asynchronously", function_name)
            return {"status": "invoked", "statusCode": response["StatusCode"]}

        except ClientError as e:
            error_message = f"Failed to invoke Lambda function {function_name}: {e}"
            self.logger.exception(error_message)
            raise LambdaError(error_message) from None

    def call_bedrock_model(
        self,
        model_id: str,
        prompt: str,
        max_tokens: int = 1000,
        temperature: float = 0.7,
    ) -> str:
        """
        Call AWS Bedrock model for AI inference.

        Args:
            model_id: Bedrock model identifier
            prompt: Input prompt for the model
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature

        Returns:
            Model response text

        Raises:
            LambdaError: If Bedrock call fails
        """
        try:
            self.logger.info("Calling Bedrock model: %s", model_id)

            # Prepare request body based on model type
            if "claude" in model_id.lower():
                body = {
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": temperature,
                }
            else:
                # Generic format for other models
                body = {
                    "inputText": prompt,
                    "textGenerationConfig": {
                        "maxTokenCount": max_tokens,
                        "temperature": temperature,
                    },
                }

            response = self.bedrock_client.invoke_model(
                modelId=model_id, body=json.dumps(body)
            )

            response_body = json.loads(response["body"].read())

            # Extract text based on model type
            if "claude" in model_id.lower():
                text = response_body["content"][0]["text"]
            else:
                text = response_body.get("results", [{}])[0].get("outputText", "")

            self.logger.info("Bedrock model %s responded successfully", model_id)
            return text

        except ClientError as e:
            error_message = f"Failed to call Bedrock model {model_id}: {e}"
            self.logger.exception(error_message)
            raise LambdaError(error_message) from None

    def put_cloudwatch_metrics(
        self, namespace: str, metrics: list[dict[str, Any]]
    ) -> bool:
        """
        Put custom metrics to CloudWatch.

        Args:
            namespace: CloudWatch namespace
            metrics: List of metric dictionaries

        Returns:
            True if successful, False otherwise
        """
        try:
            self.logger.info(
                "Putting %s metrics to CloudWatch namespace: %s",
                len(metrics),
                namespace,
            )

            metric_data = []
            for metric in metrics:
                metric_item = {
                    "MetricName": metric["name"],
                    "Value": metric["value"],
                    "Unit": metric.get("unit", "Count"),
                    "Timestamp": datetime.now(UTC),
                }

                if "dimensions" in metric:
                    metric_item["Dimensions"] = [
                        {"Name": k, "Value": str(v)}
                        for k, v in metric["dimensions"].items()
                    ]

                metric_data.append(metric_item)

            # CloudWatch allows max 20 metrics per request
            for i in range(0, len(metric_data), 20):
                batch = metric_data[i : i + 20]

                self.cloudwatch.put_metric_data(Namespace=namespace, MetricData=batch)

            self.logger.info("Successfully put %s metrics to CloudWatch", len(metrics))
            return True

        except ClientError as e:
            self.logger.exception("Failed to put CloudWatch metrics: %s", str(e))
            return False

    def get_parameter_store_value(self, parameter_name: str) -> str | None:
        """
        Get value from AWS Systems Manager Parameter Store.

        Args:
            parameter_name: Parameter name

        Returns:
            Parameter value or None if not found
        """
        try:
            ssm_client = boto3.client("ssm", region_name=self.region)

            response = ssm_client.get_parameter(
                Name=parameter_name, WithDecryption=True
            )

            return response["Parameter"]["Value"]

        except ClientError as e:
            if e.response["Error"]["Code"] == "ParameterNotFound":
                self.logger.warning("Parameter not found: %s", parameter_name)
                return None
            self.logger.exception(
                "Failed to get parameter %s: %s", parameter_name, str(e)
            )
            return None

    def send_sns_notification(
        self, topic_arn: str, message: str, subject: str | None = None
    ) -> bool:
        """
        Send notification via AWS SNS.

        Args:
            topic_arn: SNS topic ARN
            message: Message content
            subject: Message subject (optional)

        Returns:
            True if successful, False otherwise
        """
        try:
            sns_client = boto3.client("sns", region_name=self.region)

            params = {"TopicArn": topic_arn, "Message": message}

            if subject:
                params["Subject"] = subject

            response = sns_client.publish(**params)

            self.logger.info(
                "SNS notification sent successfully: %s", response["MessageId"]
            )
            return True

        except ClientError as e:
            self.logger.exception("Failed to send SNS notification: %s", str(e))
            return False

    def get_secret_value(self, secret_name: str) -> dict[str, Any] | None:
        """
        Get secret from AWS Secrets Manager.

        Args:
            secret_name: Secret name

        Returns:
            Secret value dictionary or None if not found
        """
        try:
            secrets_client = boto3.client("secretsmanager", region_name=self.region)

            response = secrets_client.get_secret_value(SecretId=secret_name)

            # Parse JSON secret
            secret_string = response["SecretString"]
            return json.loads(secret_string)

        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceNotFoundException":
                self.logger.warning("Secret not found: %s", secret_name)
                return None
            self.logger.exception(
                "Failed to get secret %s: %s", secret_name, str(e)
            )
            return None

    def create_presigned_url(
        self, bucket_name: str, object_key: str, expiration: int = 3600
    ) -> str | None:
        """
        Create presigned URL for S3 object.

        Args:
            bucket_name: S3 bucket name
            object_key: S3 object key
            expiration: URL expiration time in seconds

        Returns:
            Presigned URL or None if failed
        """
        try:
            s3_client = boto3.client("s3", region_name=self.region)

            url = s3_client.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket_name, "Key": object_key},
                ExpiresIn=expiration,
            )

            self.logger.info(
                "Generated presigned URL for s3://%s/%s", bucket_name, object_key
            )
            return url

        except ClientError as e:
            self.logger.exception("Failed to generate presigned URL: %s", str(e))
            return None


class DynamoDBHelper:
    """
    Helper class for DynamoDB operations in Lambda functions.
    """

    def __init__(
        self, table_name: str, region: str | None = None, logger: LambdaLogger = None
    ) -> None:
        """
        Initialize DynamoDB helper.

        Args:
            table_name: DynamoDB table name
            region: AWS region
            logger: Logger instance
        """
        self.table_name = table_name
        self.region = region or os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
        self.logger = logger or LambdaLogger("dynamodb-helper")

        self.dynamodb = boto3.resource("dynamodb", region_name=self.region)
        self.table = self.dynamodb.Table(table_name)

    def batch_write_with_retry(
        self, items: list[dict[str, Any]], max_retries: int = 3
    ) -> dict[str, Any]:
        """
        Batch write items with automatic retry for unprocessed items.

        Args:
            items: List of items to write
            max_retries: Maximum number of retries

        Returns:
            Write result summary
        """
        written_items = 0
        failed_items = []
        retry_count = 0

        remaining_items = items.copy()

        while remaining_items and retry_count <= max_retries:
            try:
                with self.table.batch_writer() as batch:
                    for item in remaining_items:
                        batch.put_item(Item=item)

                written_items += len(remaining_items)
                remaining_items = []

            except ClientError as e:
                retry_count += 1
                self.logger.warning("Batch write retry %s: %s", retry_count, e)

                if retry_count > max_retries:
                    failed_items.extend(remaining_items)
                    remaining_items = []

        return {
            "written_items": written_items,
            "failed_items": len(failed_items),
            "success_rate": written_items / len(items) if items else 0,
            "retry_count": retry_count,
        }

    def query_with_pagination(
        self,
        key_condition_expression: str,
        expression_attribute_values: dict[str, Any],
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        """
        Query DynamoDB with automatic pagination.

        Args:
            key_condition_expression: Key condition expression
            expression_attribute_values: Expression attribute values
            limit: Maximum items to return

        Returns:
            List of items
        """
        items = []
        last_evaluated_key = None

        while len(items) < limit:
            query_params = {
                "KeyConditionExpression": key_condition_expression,
                "ExpressionAttributeValues": expression_attribute_values,
                "Limit": min(1000, limit - len(items)),
            }

            if last_evaluated_key:
                query_params["ExclusiveStartKey"] = last_evaluated_key

            try:
                response = self.table.query(**query_params)

                items.extend(response.get("Items", []))
                last_evaluated_key = response.get("LastEvaluatedKey")

                if not last_evaluated_key:
                    break

            except ClientError as e:
                self.logger.exception("DynamoDB query error: %s", str(e))
                break

        return items[:limit]


# Convenience functions
def get_environment_config() -> dict[str, str]:
    """Get common environment configuration for Lambda functions."""
    return {
        "region": os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
        "log_level": os.environ.get("LOG_LEVEL", "INFO"),
        "environment": os.environ.get("ENVIRONMENT", "dev"),
    }


def create_lambda_response(
    status_code: int, body: Any, headers: dict[str, str] | None = None
) -> dict[str, Any]:
    """Create standardized Lambda response."""
    default_headers = {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token",
        "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
    }

    if headers:
        default_headers.update(headers)

    return {
        "statusCode": status_code,
        "headers": default_headers,
        "body": json.dumps(body, default=str) if not isinstance(body, str) else body,
    }
