"""
Error handling utilities for AWS Lambda functions.

Provides standardized error handling and response formatting for Lambda functions.
"""

import json
import traceback
from datetime import UTC, datetime
from typing import Any

# Constants
HTTP_INTERNAL_SERVER_ERROR = 500

from botocore.exceptions import ClientError


class LambdaError(Exception):
    """Base exception class for Lambda function errors."""

    def __init__(
        self, message: str, error_code: str = "LAMBDA_ERROR", status_code: int = 500
    ) -> None:
        """
        Initialize Lambda error.

        Args:
            message: Error message
            error_code: Error code for categorization
            status_code: HTTP status code
        """
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.status_code = status_code


class ValidationError(LambdaError):
    """Exception for validation errors."""

    def __init__(self, message: str, field: str | None = None) -> None:
        """
        Initialize validation error.

        Args:
            message: Error message
            field: Field that failed validation
        """
        super().__init__(message, "VALIDATION_ERROR", 400)
        self.field = field


class NotFoundError(LambdaError):
    """Exception for resource not found errors."""

    def __init__(self, resource: str, identifier: str) -> None:
        """
        Initialize not found error.

        Args:
            resource: Resource type
            identifier: Resource identifier
        """
        message = f"{resource} not found: {identifier}"
        super().__init__(message, "NOT_FOUND", 404)
        self.resource = resource
        self.identifier = identifier


class DynamoDBError(LambdaError):
    """Exception for DynamoDB operation errors."""

    def __init__(self, message: str, operation: str | None = None) -> None:
        """
        Initialize DynamoDB error.

        Args:
            message: Error message
            operation: DynamoDB operation that failed
        """
        super().__init__(message, "DYNAMODB_ERROR", 500)
        self.operation = operation


class LambdaErrorHandler:
    """
    Centralized error handling for Lambda functions.
    """

    def __init__(self, function_name: str) -> None:
        """
        Initialize error handler.

        Args:
            function_name: Name of the Lambda function
        """
        self.function_name = function_name

    def handle_error(
        self, error: Exception, context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """
        Handle and format error for Lambda response.

        Args:
            error: Exception to handle
            context: Additional context information

        Returns:
            Formatted error response
        """
        # Determine error details
        if isinstance(error, LambdaError):
            status_code = error.status_code
            error_code = error.error_code
            message = error.message
        elif isinstance(error, ClientError):
            status_code = 500
            error_code = "AWS_CLIENT_ERROR"
            message = f"AWS service error: {error.response['Error']['Message']}"
        elif isinstance(error, ValueError):
            status_code = 400
            error_code = "VALUE_ERROR"
            message = str(error)
        elif isinstance(error, KeyError):
            status_code = 400
            error_code = "KEY_ERROR"
            message = f"Missing required field: {error!s}"
        else:
            status_code = 500
            error_code = "INTERNAL_ERROR"
            message = "An unexpected error occurred"

        # Create error response
        error_response = {
            "error": {
                "code": error_code,
                "message": message,
                "function": self.function_name,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        }

        # Add context if provided
        if context:
            error_response["error"]["context"] = context

        # Add traceback for internal errors (in development)
        if status_code >= HTTP_INTERNAL_SERVER_ERROR:
            error_response["error"]["traceback"] = traceback.format_exc()

        return {
            "statusCode": status_code,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token",
                "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
            },
            "body": json.dumps(error_response),
        }

    def validate_required_fields(
        self, data: dict[str, Any], required_fields: list[str]
    ) -> None:
        """
        Validate that required fields are present in data.

        Args:
            data: Data dictionary to validate
            required_fields: List of required field names

        Raises:
            ValidationError: If required fields are missing
        """
        missing_fields = [
            field
            for field in required_fields
            if field not in data or data[field] is None
        ]

        if missing_fields:
            msg = f"Missing required fields: {', '.join(missing_fields)}"
            raise ValidationError(
                msg,
                field=missing_fields[0],
            ) from None

    def validate_field_types(
        self, data: dict[str, Any], field_types: dict[str, type]
    ) -> None:
        """
        Validate field types in data.

        Args:
            data: Data dictionary to validate
            field_types: Dictionary of field_name -> expected_type

        Raises:
            ValidationError: If field types are incorrect
        """
        for field, expected_type in field_types.items():
            if (
                field in data
                and data[field] is not None
                and not isinstance(data[field], expected_type)
            ):
                msg = f"Field '{field}' must be of type {expected_type.__name__}, got {type(data[field]).__name__}"
                raise ValidationError(
                    msg,
                    field=field,
                ) from None

    def create_success_response(
        self, data: Any, status_code: int = 200, message: str | None = None
    ) -> dict[str, Any]:
        """
        Create a successful Lambda response.

        Args:
            data: Response data
            status_code: HTTP status code
            message: Optional success message

        Returns:
            Formatted success response
        """
        response_body = {
            "success": True,
            "data": data,
            "timestamp": datetime.now(UTC).isoformat(),
        }

        if message:
            response_body["message"] = message

        return {
            "statusCode": status_code,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token",
                "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
            },
            "body": json.dumps(response_body, default=str),
        }

    def wrap_handler(self, handler_func):
        """
        Decorator to wrap Lambda handler with error handling.

        Args:
            handler_func: Lambda handler function to wrap

        Returns:
            Wrapped handler function
        """

        def wrapped_handler(event, context):
            try:
                return handler_func(event, context)
            except Exception as e:
                return self.handle_error(e, {"event": event})

        return wrapped_handler


def handle_dynamodb_error(
    error: ClientError, operation: str | None = None
) -> DynamoDBError:
    """
    Convert DynamoDB ClientError to DynamoDBError.

    Args:
        error: DynamoDB ClientError
        operation: Operation that failed

    Returns:
        DynamoDBError instance
    """
    error_code = error.response["Error"]["Code"]
    error_message = error.response["Error"]["Message"]

    if error_code == "ResourceNotFoundException":
        return NotFoundError("DynamoDB table", operation or "unknown")
    if error_code == "ValidationException":
        return ValidationError(f"DynamoDB validation error: {error_message}")
    if error_code == "ConditionalCheckFailedException":
        return ValidationError("Conditional check failed")
    if error_code == "ProvisionedThroughputExceededException":
        return DynamoDBError("DynamoDB throughput exceeded", operation)
    return DynamoDBError(f"DynamoDB error ({error_code}): {error_message}", operation)


def validate_event_structure(event: dict[str, Any], required_keys: list[str]) -> None:
    """
    Validate Lambda event structure.

    Args:
        event: Lambda event dictionary
        required_keys: List of required keys in event

    Raises:
        ValidationError: If event structure is invalid
    """
    if not isinstance(event, dict):
        msg = "Event must be a dictionary"
        raise ValidationError(msg) from None

    missing_keys = [key for key in required_keys if key not in event]
    if missing_keys:
        msg = f"Missing required event keys: {', '.join(missing_keys)}"
        raise ValidationError(msg) from None


def parse_event_body(event: dict[str, Any]) -> dict[str, Any]:
    """
    Parse JSON body from Lambda event.

    Args:
        event: Lambda event dictionary

    Returns:
        Parsed body dictionary

    Raises:
        ValidationError: If body is invalid JSON
    """
    body = event.get("body")
    if not body:
        return {}

    if isinstance(body, str):
        try:
            return json.loads(body)
        except json.JSONDecodeError as e:
            msg = f"Invalid JSON in request body: {e!s}"
            raise ValidationError(msg) from None
    elif isinstance(body, dict):
        return body
    else:
        msg = "Request body must be JSON string or dictionary"
        raise ValidationError(msg) from None
