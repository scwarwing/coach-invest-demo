#!/usr/bin/env python3
"""
AWS Lambda handler for Portfolio Pipeline operations.

This Lambda function provides REST API endpoints for processing portfolio snapshots
and managing portfolio-level analytics through the portfolio pipeline.

🔒 AUTHENTICATION: Protected by AWS API Gateway API Keys
📊 PAGINATION: Uses shared DynamoDB pagination utilities for unlimited data retrieval
⚡ PERFORMANCE: Optimized with connection pooling, caching, and efficient queries
"""

import json
import logging
import os
from datetime import UTC, datetime
from typing import Any

import boto3

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Import shared services
try:
    from shared.services.portfolio_pipeline import PortfolioPipeline
except ImportError:
    # Fallback for Lambda layer imports
    from portfolio_pipeline import PortfolioPipeline

# Initialize AWS clients with connection pooling
dynamodb = boto3.resource("dynamodb")

# Cache DynamoDB tables to avoid repeated table object creation
_table_cache = {}


def get_dynamodb_table(table_type: str):
    """Get cached DynamoDB table instance with optimized connection pooling."""
    table_name = get_table_name(table_type)
    if table_name not in _table_cache:
        _table_cache[table_name] = dynamodb.Table(table_name)
    return _table_cache[table_name]


# Initialize services (lazy loading pattern for optimal Lambda cold start)
_pipeline = None


def get_pipeline():
    """Get cached pipeline instance."""
    global _pipeline
    if _pipeline is None:
        _pipeline = PortfolioPipeline(logger=logger)
    return _pipeline


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """
    Main Lambda handler for portfolio pipeline operations.

    🔒 AUTHENTICATION: Protected by AWS API Gateway API Keys

    Supported actions:
    - process_portfolio_snapshots: Process portfolio snapshots for a date range
    - get_portfolio_snapshots: Retrieve portfolio snapshots (unlimited pagination)
    - get_latest_portfolio: Get latest portfolio data
    - health_check: Check service health

    Args:
        event: Lambda event containing action and parameters
        context: Lambda context object

    Returns:
        HTTP response with results or error
    """
    try:
        logger.info(
            f"Processing request: {event.get('httpMethod', 'DIRECT')} {event.get('path', 'N/A')}"
        )

        # Handle CORS preflight
        if event.get("httpMethod") == "OPTIONS":
            return create_cors_response(200, {"message": "CORS preflight"})

        # Parse request using optimized parser
        body, action, is_http_request = parse_lambda_event(event)

        if not action:
            logger.error(f"Missing action field. Event keys: {list(event.keys())}")
            msg = "Missing required field: action"
            raise ValidationError(msg)

        # Route to appropriate handler
        if action == "process_portfolio_snapshots":
            return handle_process_portfolio_snapshots(body, is_http_request)
        if action == "get_portfolio_snapshots":
            return handle_get_portfolio_snapshots(body, is_http_request)
        if action == "get_latest_portfolio":
            return handle_get_latest_portfolio(body, is_http_request)
        if action == "health_check":
            return handle_health_check(is_http_request)
        msg = f"Unsupported action: {action}"
        raise ValueError(msg)

    except Exception as e:
        logger.exception(f"Lambda handler error: {e}")
        if "httpMethod" in event:
            return create_cors_response(
                500,
                {"success": False, "error": str(e), "message": "Internal server error"},
            )
        raise


def handle_process_portfolio_snapshots(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle portfolio snapshot processing request.

    Args:
        body: Request body containing processing parameters
        is_http_request: Whether this is an HTTP request

    Returns:
        Response dictionary
    """
    try:
        # Validate required fields using centralized validation
        validate_required_fields(
            body, ["portfolio_id", "user_id", "start_date", "end_date"]
        )

        portfolio_id = body["portfolio_id"]
        user_id = body["user_id"]
        start_date = body["start_date"]
        end_date = body["end_date"]
        synthetic_portfolio_id = body.get("synthetic_portfolio_id")

        logger.info(
            f"Processing portfolio snapshots for {portfolio_id} from {start_date} to {end_date}"
        )
        if synthetic_portfolio_id:
            logger.info(
                f"Using synthetic portfolio benchmark: {synthetic_portfolio_id}"
            )

        # Process portfolio snapshots using cached pipeline
        results = get_pipeline().process_portfolio_snapshots(
            portfolio_id=portfolio_id,
            user_id=user_id,
            start_date=start_date,
            end_date=end_date,
            synthetic_portfolio_id=synthetic_portfolio_id,
        )

        # Return response
        if is_http_request:
            return create_cors_response(
                200,
                {
                    "success": True,
                    "data": results,
                    "message": f"Successfully processed portfolio snapshots for {portfolio_id}",
                },
            )
        return {
            "status": "success",
            "message": f"Successfully processed portfolio snapshots for {portfolio_id}",
            "data": results,
        }

    except Exception as e:
        logger.exception(f"Portfolio snapshot processing error: {e}")
        if is_http_request:
            return create_cors_response(
                400,
                {
                    "success": False,
                    "error": str(e),
                    "message": "Portfolio snapshot processing failed",
                },
            )
        raise


def handle_get_portfolio_snapshots(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle portfolio snapshot retrieval request with unlimited pagination.

    Delegates to PortfolioPipeline.get_portfolio_snapshots_optimized() for core logic.

    Args:
        body: Request body containing query parameters
        is_http_request: Whether this is an HTTP request

    Returns:
        Response dictionary
    """
    try:
        # Validate required fields
        validate_required_fields(body, ["portfolio_id"])

        portfolio_id = body["portfolio_id"]
        start_date = body.get("start_date")
        end_date = body.get("end_date")
        limit = safe_int_conversion(body.get("limit"), 0)  # 0 means no limit

        logger.info(
            f"Delegating portfolio snapshot retrieval to PortfolioPipeline for {portfolio_id}"
        )

        # Use PortfolioPipeline service for core logic
        pipeline = get_pipeline()
        result = pipeline.get_portfolio_snapshots(
            portfolio_id=portfolio_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )

        # Return response
        if is_http_request:
            return create_cors_response(
                200,
                {
                    "success": True,
                    "data": {
                        "snapshots": result["snapshots"],
                        "count": result["count"],
                        "portfolio_id": result["portfolio_id"],
                        "date_range": result["date_range"],
                    },
                    "message": result["message"],
                },
            )
        return {
            "status": result["status"],
            "message": result["message"],
            "data": {"snapshots": result["snapshots"], "count": result["count"]},
        }

    except Exception as e:
        logger.exception(f"Portfolio snapshot retrieval error: {e}")
        if is_http_request:
            return create_cors_response(
                500,
                {
                    "success": False,
                    "error": str(e),
                    "message": "Portfolio snapshot retrieval failed",
                },
            )
        raise


def handle_get_latest_portfolio(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle latest portfolio retrieval request.

    Args:
        body: Request body containing query parameters
        is_http_request: Whether this is an HTTP request

    Returns:
        Response dictionary
    """
    try:
        # Validate required fields
        validate_required_fields(body, ["portfolio_id"])

        portfolio_id = body["portfolio_id"]

        logger.info(f"Retrieving latest portfolio for {portfolio_id}")

        # Get latest portfolio using cached pipeline
        portfolio = get_pipeline().get_latest_portfolio(portfolio_id)

        if portfolio:
            # Convert to response format with Decimal handling - return ALL fields
            portfolio_data = {
                # Primary keys
                "portfolio_id": portfolio.portfolio_id,
                "trading_date": portfolio.trading_date.isoformat(),
                # Portfolio metadata
                "user_id": portfolio.user_id,
                "name": portfolio.name,
                "description": portfolio.description,
                # Portfolio composition summary (convert Decimal to float)
                "tickers": portfolio.tickers,
                "position_weights": {
                    k: float(v) for k, v in (portfolio.position_weights or {}).items()
                },
                "position_active_weights": {
                    k: float(v)
                    for k, v in (portfolio.position_active_weights or {}).items()
                },
                "number_of_positions": portfolio.number_of_positions,
                # Portfolio-level financial metrics
                "cash_balance": float(portfolio.cash_balance),
                "total_market_value": float(portfolio.total_market_value),
                "total_invested": float(portfolio.total_invested),
                # Portfolio-level gain/loss tracking
                "realized_gains": float(portfolio.realized_gains),
                "realized_losses": float(portfolio.realized_losses),
                "unrealized_gains": float(portfolio.unrealized_gains),
                "unrealized_losses": float(portfolio.unrealized_losses),
                "realized_gain_loss": float(portfolio.realized_gain_loss),
                "unrealized_gain_loss": float(portfolio.unrealized_gain_loss),
                "total_gain_loss": float(portfolio.total_gain_loss),
                # Portfolio-level performance metrics
                "daily_return": float(portfolio.daily_return),
                "cumulative_return": float(portfolio.cumulative_return),
                # Active weight analytics
                "synthetic_portfolio_id": portfolio.synthetic_portfolio_id,
                "active_weight": float(portfolio.active_weight),
                "tracking_error": float(portfolio.tracking_error),
                "information_ratio": float(portfolio.information_ratio),
                "active_cumulative_return": float(portfolio.active_cumulative_return),
                # Overweight position metrics
                "overweight_total_market_value": float(
                    portfolio.overweight_total_market_value
                ),
                "overweight_realized_gains": float(portfolio.overweight_realized_gains),
                "overweight_realized_losses": float(
                    portfolio.overweight_realized_losses
                ),
                "overweight_unrealized_gains": float(
                    portfolio.overweight_unrealized_gains
                ),
                "overweight_unrealized_losses": float(
                    portfolio.overweight_unrealized_losses
                ),
                "overweight_daily_return": float(portfolio.overweight_daily_return),
                "overweight_cumulative_return": float(
                    portfolio.overweight_cumulative_return
                ),
                # Underweight position metrics
                "underweight_total_market_value": float(
                    portfolio.underweight_total_market_value
                ),
                "underweight_realized_gains": float(
                    portfolio.underweight_realized_gains
                ),
                "underweight_realized_losses": float(
                    portfolio.underweight_realized_losses
                ),
                "underweight_unrealized_gains": float(
                    portfolio.underweight_unrealized_gains
                ),
                "underweight_unrealized_losses": float(
                    portfolio.underweight_unrealized_losses
                ),
                "underweight_daily_return": float(portfolio.underweight_daily_return),
                "underweight_cumulative_return": float(
                    portfolio.underweight_cumulative_return
                ),
            }

            # Return response
            if is_http_request:
                return create_cors_response(
                    200,
                    {
                        "success": True,
                        "data": portfolio_data,
                        "message": f"Retrieved latest portfolio {portfolio_id}",
                    },
                )
            return {
                "status": "success",
                "message": f"Retrieved latest portfolio {portfolio_id}",
                "data": portfolio_data,
            }
        # Portfolio not found
        if is_http_request:
            return create_cors_response(
                404,
                {
                    "success": False,
                    "error": "Portfolio not found",
                    "message": f"Portfolio {portfolio_id} not found",
                },
            )
        return {
            "status": "error",
            "error": "Portfolio not found",
            "message": f"Portfolio {portfolio_id} not found",
        }

    except Exception as e:
        logger.exception(f"Latest portfolio retrieval error: {e}")
        if is_http_request:
            return create_cors_response(
                500,
                {
                    "success": False,
                    "error": str(e),
                    "message": "Latest portfolio retrieval failed",
                },
            )
        raise


def handle_health_check(is_http_request: bool = True) -> dict[str, Any]:
    """
    Handle health check request.

    Args:
        is_http_request: Whether this is an HTTP request

    Returns:
        Health check response
    """
    health_data = {
        "service": "portfolio-pipeline-handler",
        "status": "healthy",
        "version": "2.0.0",
        "features": {
            "unlimited_pagination": True,
            "api_key_auth": True,
            "connection_pooling": True,
            "optimized_queries": True,
        },
        "capabilities": [
            "process_portfolio_snapshots",
            "get_portfolio_snapshots",
            "get_latest_portfolio",
            "health_check",
        ],
        "timestamp": datetime.now(UTC).isoformat(),
    }

    if is_http_request:
        return create_cors_response(
            200, {"success": True, "data": health_data, "message": "Service is healthy"}
        )
    return {"status": "success", "data": health_data, "message": "Service is healthy"}


# Utility functions for optimized Lambda operations
def get_table_name(table_type: str) -> str:
    """Get DynamoDB table name from environment or default."""
    table_mapping = {
        "portfolio-snapshots": os.getenv(
            "PORTFOLIO_SNAPSHOTS_TABLE", "llm-investing-coach-dev-portfolio-snapshot"
        ),
        "portfolios": os.getenv(
            "PORTFOLIOS_TABLE", "llm-investing-coach-dev-portfolio"
        ),
    }
    return table_mapping.get(table_type, f"llm-investing-coach-dev-{table_type}")


def parse_lambda_event(
    event: dict[str, Any],
) -> tuple[dict[str, Any], str | None, bool]:
    """
    Parse Lambda event with optimized handling for both HTTP and direct invocation.

    Returns:
        tuple: (body, action, is_http_request)
    """
    if "httpMethod" in event:
        # HTTP API Gateway event
        http_method = event.get("httpMethod", "")
        path = event.get("path", "")
        query_params = event.get("queryStringParameters") or {}

        # Special handling for GET /portfolios endpoint
        if http_method == "GET" and "/portfolios" in path:
            action = query_params.get("action", "get_portfolio_snapshots")
            body = {
                "action": action,
                "portfolio_id": query_params.get("portfolio_id", "demo_1_portfolio_1"),
                "user_id": query_params.get("user_id", "demo_user_1"),
                "start_date": query_params.get("start_date"),
                "end_date": query_params.get("end_date"),
                "limit": safe_int_conversion(query_params.get("limit"), 0),
                "synthetic_portfolio_id": query_params.get("synthetic_portfolio_id"),
            }
        else:
            body_str = event.get("body", "{}")
            if isinstance(body_str, str) and body_str:
                body = json.loads(body_str)
            else:
                body = body_str if body_str else {}
            action = body.get("action")
        return body, action, True
    # Direct Lambda invocation
    body = event.get("body", event) if "body" in event else event
    action = body.get("action")
    return body, action, False


def validate_required_fields(body: dict[str, Any], required_fields: list[str]) -> None:
    """Validate required fields with descriptive error messages."""
    missing_fields = [
        field for field in required_fields if field not in body or body[field] is None
    ]
    if missing_fields:
        msg = f"Missing required fields: {', '.join(missing_fields)}"
        raise ValueError(msg)


def safe_int_conversion(value: Any, default: int = 0) -> int:
    """Safely convert value to integer with fallback."""
    if value is None:
        return default
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def create_cors_response(status_code: int, body: Any) -> dict[str, Any]:
    """Create optimized CORS-enabled HTTP response."""
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token",
            "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
            "Cache-Control": "no-cache" if status_code >= 400 else "max-age=300",
        },
        "body": json.dumps(body, default=str),
    }


class ValidationError(Exception):
    """Custom validation error for better error handling."""
