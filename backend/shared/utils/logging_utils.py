"""
Logging utilities for AWS Lambda functions.

Provides structured logging optimized for CloudWatch Logs.
"""

import json
import logging
import os
from datetime import UTC, datetime
from typing import Any


class LambdaLogger:
    """
    Structured logger for Lambda functions optimized for CloudWatch.
    """

    def __init__(self, function_name: str, log_level: str | None = None) -> None:
        """
        Initialize Lambda logger.

        Args:
            function_name: Name of the Lambda function
            log_level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        """
        self.function_name = function_name
        self.logger = logging.getLogger(function_name)

        # Set log level from environment or parameter
        level = log_level or os.environ.get("LOG_LEVEL", "INFO")
        self.logger.setLevel(getattr(logging, level.upper()))

        # Configure handler if not already configured
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
            )
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

    def _create_log_entry(
        self, level: str, message: str, context: dict[str, Any] | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        """
        Create structured log entry.

        Args:
            level: Log level
            message: Log message
            context: Additional context data
            **kwargs: Additional fields

        Returns:
            Structured log entry
        """
        log_entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": level,
            "function": self.function_name,
            "message": message,
        }

        if context:
            log_entry["context"] = context

        # Add any additional fields
        for key, value in kwargs.items():
            if key not in log_entry:
                log_entry[key] = value

        return log_entry

    def debug(
        self, message: str, context: dict[str, Any] | None = None, **kwargs: Any
    ) -> None:
        """Log debug message."""
        log_entry = self._create_log_entry("DEBUG", message, context, **kwargs)
        self.logger.debug(json.dumps(log_entry))

    def info(
        self, message: str, context: dict[str, Any] | None = None, **kwargs: Any
    ) -> None:
        """Log info message."""
        log_entry = self._create_log_entry("INFO", message, context, **kwargs)
        self.logger.info(json.dumps(log_entry))

    def warning(
        self, message: str, context: dict[str, Any] | None = None, **kwargs: Any
    ) -> None:
        """Log warning message."""
        log_entry = self._create_log_entry("WARNING", message, context, **kwargs)
        self.logger.warning(json.dumps(log_entry))

    def error(
        self,
        message: str,
        context: dict[str, Any] | None = None,
        error: Exception | None = None,
        **kwargs,
    ) -> None:
        """Log error message."""
        log_entry = self._create_log_entry("ERROR", message, context, **kwargs)

        if error:
            log_entry["error"] = {
                "type": type(error).__name__,
                "message": str(error),
            }

        self.logger.error(json.dumps(log_entry))

    def critical(
        self,
        message: str,
        context: dict[str, Any] | None = None,
        error: Exception | None = None,
        **kwargs,
    ) -> None:
        """Log critical message."""
        log_entry = self._create_log_entry("CRITICAL", message, context, **kwargs)

        if error:
            log_entry["error"] = {
                "type": type(error).__name__,
                "message": str(error),
            }

        self.logger.critical(json.dumps(log_entry))

    def log_lambda_start(self, event: dict[str, Any], context: Any = None) -> None:
        """Log Lambda function start."""
        self.info(
            "Lambda function started",
            context={
                "event_keys": list(event.keys()) if event else [],
                "request_id": getattr(context, "aws_request_id", None)
                if context
                else None,
            },
        )

    def log_lambda_end(
        self, duration_ms: float | None = None, context: Any = None
    ) -> None:
        """Log Lambda function end."""
        log_context = {}

        if duration_ms is not None:
            log_context["duration_ms"] = duration_ms

        if context:
            log_context["request_id"] = getattr(context, "aws_request_id", None)
            log_context["remaining_time_ms"] = getattr(
                context, "get_remaining_time_in_millis", lambda: None
            )()

        self.info("Lambda function completed", context=log_context)

    def log_performance_metric(
        self,
        metric_name: str,
        value: float,
        unit: str = "Count",
        dimensions: dict[str, str] | None = None,
    ) -> None:
        """Log performance metric."""
        self.info(
            f"Performance metric: {metric_name}",
            context={
                "metric_name": metric_name,
                "value": value,
                "unit": unit,
                "dimensions": dimensions or {},
            },
        )

    def log_business_event(
        self,
        event_type: str,
        event_data: dict[str, Any],
        user_id: str | None = None,
        portfolio_id: str | None = None,
    ) -> None:
        """Log business event for analytics."""
        context = {
            "event_type": event_type,
            "event_data": event_data,
        }

        if user_id:
            context["user_id"] = user_id

        if portfolio_id:
            context["portfolio_id"] = portfolio_id

        self.info(f"Business event: {event_type}", context=context)

    def log_api_call(
        self,
        service: str,
        operation: str,
        duration_ms: float | None = None,
        success: bool = True,
        error_message: str | None = None,
    ) -> None:
        """Log external API call."""
        context = {
            "service": service,
            "operation": operation,
            "success": success,
        }

        if duration_ms is not None:
            context["duration_ms"] = duration_ms

        if error_message:
            context["error_message"] = error_message

        level = "info" if success else "error"
        message = f"API call to {service}.{operation}"

        getattr(self, level)(message, context=context)

    def log_dynamodb_operation(
        self,
        table_name: str,
        operation: str,
        item_count: int | None = None,
        duration_ms: float | None = None,
        success: bool = True,
    ) -> None:
        """Log DynamoDB operation."""
        context = {
            "table_name": table_name,
            "operation": operation,
            "success": success,
        }

        if item_count is not None:
            context["item_count"] = item_count

        if duration_ms is not None:
            context["duration_ms"] = duration_ms

        level = "info" if success else "error"
        message = f"DynamoDB {operation} on {table_name}"

        getattr(self, level)(message, context=context)


def create_lambda_logger(function_name: str) -> LambdaLogger:
    """
    Create a Lambda logger instance.

    Args:
        function_name: Name of the Lambda function

    Returns:
        LambdaLogger instance
    """
    return LambdaLogger(function_name)


def log_cold_start(logger: LambdaLogger) -> None:
    """
    Log Lambda cold start event.

    Args:
        logger: Logger instance
    """
    logger.info(
        "Lambda cold start detected",
        context={
            "cold_start": True,
            "initialization_time": datetime.now(UTC).isoformat(),
        },
    )


def log_memory_usage(logger: LambdaLogger, context: Any = None) -> None:
    """
    Log Lambda memory usage.

    Args:
        logger: Logger instance
        context: Lambda context object
    """
    if context:
        memory_limit = getattr(context, "memory_limit_in_mb", None)
        if memory_limit:
            logger.log_performance_metric(
                "memory_limit_mb", float(memory_limit), "Megabytes"
            )


class PerformanceTimer:
    """
    Context manager for timing operations.
    """

    def __init__(self, logger: LambdaLogger, operation_name: str) -> None:
        """
        Initialize performance timer.

        Args:
            logger: Logger instance
            operation_name: Name of the operation being timed
        """
        self.logger = logger
        self.operation_name = operation_name
        self.start_time = None

    def __enter__(self) -> "PerformanceTimer":
        """Start timing."""
        self.start_time = datetime.now(UTC)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        """End timing and log result."""
        if self.start_time:
            duration = (datetime.now(UTC) - self.start_time).total_seconds() * 1000
            success = exc_type is None

            self.logger.log_performance_metric(
                f"{self.operation_name}_duration_ms", duration, "Milliseconds"
            )

            if not success:
                self.logger.error(
                    "Operation failed: %s",
                    self.operation_name,
                    context={"duration_ms": duration},
                    error=exc_val,
                )
