#!/usr/bin/env python3
"""
AWS Lambda handler for Position Pipeline operations.

This Lambda function provides REST API endpoints for processing transactions
and managing position snapshots through the position pipeline.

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
from boto3.dynamodb.conditions import Key

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Import shared services
try:
    from shared.domain.portfolio import Transaction
    from shared.services.position_pipeline import PipelineConfig, PositionPipeline
except ImportError:
    # Fallback for Lambda layer imports
    from position_pipeline import PipelineConfig, PositionPipeline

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
    """Get cached pipeline instance with configuration."""
    global _pipeline
    if _pipeline is None:
        config = PipelineConfig()
        _pipeline = PositionPipeline(config=config, logger=logger)
    return _pipeline


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """
    Main Lambda handler for position pipeline operations.

    🔒 AUTHENTICATION: Protected by AWS API Gateway API Keys

    Supported actions:
    - process_transactions: Process a series of transactions through the pipeline
    - process_position_snapshots: Process position snapshots from DynamoDB transactions
    - get_transactions: Retrieve transactions for a portfolio (unlimited pagination)
    - get_snapshots: Retrieve position snapshots for a portfolio (unlimited pagination)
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

        # Initialize pipeline for actions that need it
        pipeline = None
        if action in ["process_position_snapshots"]:
            pipeline = PositionPipeline()

        # Route to appropriate handler
        if action == "process_transactions":
            return handle_process_transactions(body, is_http_request)
        if action == "process_position_snapshots":
            return handle_process_position_snapshots(pipeline, body, is_http_request)
        if action == "get_transactions":
            return handle_get_transactions(body, is_http_request)
        if action == "get_position_snapshots":
            return handle_get_position_snapshots(body, is_http_request)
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


def handle_process_transactions(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle transaction processing request.

    Args:
        body: Request body containing transaction data
        is_http_request: Whether this is an HTTP request

    Returns:
        HTTP response with processing results
    """
    try:
        # Validate required fields
        validate_required_fields(body, ["portfolio_id", "user_id", "transactions"])

        portfolio_id = body["portfolio_id"]
        user_id = body["user_id"]
        transactions = body["transactions"]
        end_date = body.get("end_date")  # Optional parameter
        synthetic_portfolio_id = body.get(
            "synthetic_portfolio_id"
        )  # Optional for benchmark weights

        if not isinstance(transactions, list):
            msg = "Transactions must be a list"
            raise ValueError(msg)

        if not transactions:
            msg = "Transactions list cannot be empty"
            raise ValueError(msg)

        logger.info(
            f"Processing {len(transactions)} transactions for portfolio {portfolio_id}"
        )
        if end_date:
            logger.info(f"Using custom end_date: {end_date}")
        if synthetic_portfolio_id:
            logger.info(
                f"Using synthetic_portfolio_id for benchmarks: {synthetic_portfolio_id}"
            )

        # Process through cached pipeline
        results = get_pipeline().process_transaction_series(
            transaction_data=transactions,
            portfolio_id=portfolio_id,
            user_id=user_id,
            end_date=end_date,
            synthetic_portfolio_id=synthetic_portfolio_id,
        )

        # Return results
        if is_http_request:
            return create_cors_response(
                200,
                {
                    "success": True,
                    "data": results,
                    "message": f"Successfully processed {len(transactions)} transactions",
                },
            )
        return {
            "status": "success",
            "message": f"Successfully processed {len(transactions)} transactions",
            "data": results,
        }

    except Exception as e:
        logger.exception(f"Transaction processing error: {e}")
        if is_http_request:
            return create_cors_response(
                400,
                {
                    "success": False,
                    "error": str(e),
                    "message": "Transaction processing failed",
                },
            )
        raise


def handle_get_transactions(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle get transactions request with unlimited pagination.

    Delegates to PositionPipeline.get_transactions() for core logic.

    Args:
        body: Request body containing query parameters
        is_http_request: Whether this is an HTTP request

    Returns:
        HTTP response with transaction data
    """
    try:
        # Validate required fields
        validate_required_fields(body, ["portfolio_id"])

        portfolio_id = body["portfolio_id"]
        start_date = body.get("start_date")
        end_date = body.get("end_date")
        limit = safe_int_conversion(body.get("limit"), 0)  # 0 means no limit

        logger.info(
            f"Delegating transaction retrieval to PositionPipeline for {portfolio_id}"
        )

        # Use PositionPipeline service for core logic
        pipeline = get_pipeline()
        result = pipeline.get_transactions(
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
                        "portfolio_id": result["portfolio_id"],
                        "transactions": result["transactions"],
                        "count": result["count"],
                        "date_range": result["date_range"],
                    },
                    "message": result["message"],
                },
            )
        return {
            "status": result["status"],
            "message": result["message"],
            "data": {"transactions": result["transactions"], "count": result["count"]},
        }

    except Exception as e:
        logger.exception(f"Transactions retrieval error: {e}")
        if is_http_request:
            return create_cors_response(
                500,
                {
                    "success": False,
                    "error": str(e),
                    "message": "Transactions retrieval failed",
                },
            )
        raise


def handle_get_position_snapshots(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle get position snapshots request with unlimited pagination.

    Delegates to PositionPipeline.get_position_snapshots() for core logic.

    Args:
        body: Request body containing query parameters
        is_http_request: Whether this is an HTTP request

    Returns:
        HTTP response with snapshot data
    """
    try:
        # Validate required fields
        validate_required_fields(body, ["portfolio_id"])

        portfolio_id = body["portfolio_id"]
        start_date = body.get("start_date")
        end_date = body.get("end_date")
        ticker = body.get("ticker")
        limit = safe_int_conversion(body.get("limit"), 0)  # 0 means no limit

        logger.info(
            f"Delegating position snapshot retrieval to PositionPipeline for {portfolio_id}"
        )

        # Use PositionPipeline service for core logic
        pipeline = get_pipeline()
        result = pipeline.get_position_snapshots(
            portfolio_id=portfolio_id,
            start_date=start_date,
            end_date=end_date,
            ticker=ticker,
            limit=limit,
        )

        # Return response
        if is_http_request:
            return create_cors_response(
                200,
                {
                    "success": True,
                    "data": {
                        "portfolio_id": result["portfolio_id"],
                        "snapshots": result["snapshots"],
                        "snapshots_by_date": result["snapshots_by_date"],
                        "count": result["count"],
                        "date_count": result["date_count"],
                        "date_range": result["date_range"],
                        "ticker_filter": result["ticker_filter"],
                    },
                    "message": result["message"],
                },
            )
        return {
            "status": result["status"],
            "message": result["message"],
            "data": {
                "snapshots": result["snapshots"],
                "snapshots_by_date": result["snapshots_by_date"],
                "count": result["count"],
            },
        }

    except Exception as e:
        logger.exception(f"Position snapshots retrieval error: {e}")
        if is_http_request:
            return create_cors_response(
                500,
                {
                    "success": False,
                    "error": str(e),
                    "message": "Position snapshots retrieval failed",
                },
            )
        raise


def handle_health_check(is_http_request: bool = True) -> dict[str, Any]:
    """
    Handle health check request.

    Args:
        is_http_request: Whether this is an HTTP request

    Returns:
        HTTP response with service health status
    """
    logger.info("Health check requested")

    health_data = {
        "service": "position-pipeline-handler",
        "status": "healthy",
        "version": "2.0.0",
        "features": {
            "unlimited_pagination": True,
            "api_key_auth": True,
            "connection_pooling": True,
            "optimized_queries": True,
        },
        "capabilities": [
            "process_transactions",
            "process_position_snapshots",
            "get_transactions",
            "get_snapshots",
            "health_check",
        ],
        "timestamp": datetime.now(UTC).isoformat(),
    }

    if is_http_request:
        return create_cors_response(
            200, {"success": True, "data": health_data, "message": "Service is healthy"}
        )
    return {"status": "success", "data": health_data, "message": "Service is healthy"}


def handle_process_position_snapshots(
    pipeline: PositionPipeline, body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle position snapshot processing request.

    This loads transactions from DynamoDB and generates position snapshots.

    Args:
        pipeline: Position pipeline instance
        body: Request body containing parameters

    Returns:
        HTTP response with processing results
    """
    # Validate required fields
    validate_required_fields(body, ["portfolio_id", "user_id"])

    # Extract and validate parameters
    portfolio_id = body["portfolio_id"]
    user_id = body["user_id"]
    start_date = body.get("start_date")
    end_date = body.get("end_date")
    synthetic_portfolio_id = body.get(
        "synthetic_portfolio_id"
    )  # Optional for benchmark weights

    # Basic validation
    if not portfolio_id or not user_id:
        msg = "portfolio_id and user_id are required"
        raise ValueError(msg)

    logger.info(f"Processing position snapshots for portfolio {portfolio_id}")

    # Load transactions from DynamoDB
    import boto3

    dynamodb = boto3.resource("dynamodb")
    transactions_table = dynamodb.Table("llm-investing-coach-dev-transaction")

    # Query transactions for this portfolio
    try:
        response = transactions_table.query(
            IndexName="PortfolioTimeIndex",
            KeyConditionExpression=Key("portfolio_id").eq(portfolio_id),
        )

        transaction_items = response.get("Items", [])

        # Convert DynamoDB items to Transaction objects, then to dictionaries
        transactions = []
        for item in transaction_items:
            try:
                # Convert Decimal types to appropriate Python types first
                clean_item = {}
                for key, value in item.items():
                    if hasattr(value, "to_eng_string"):  # Decimal type
                        clean_item[key] = float(value)
                    else:
                        clean_item[key] = value

                # Use the Transaction model's from_dynamodb_item method
                from shared.domain.portfolio import Transaction

                transaction_obj = Transaction.from_dynamodb_item(clean_item)

                # Convert to dictionary for pipeline processing
                tx_dict = {
                    "id": transaction_obj.id,
                    "user_id": transaction_obj.user_id,
                    "portfolio_id": transaction_obj.portfolio_id,
                    "type": transaction_obj.type.value,  # Convert enum to string
                    "ticker": transaction_obj.ticker,
                    "shares": transaction_obj.shares,
                    "price": transaction_obj.price,
                    "timestamp": transaction_obj.timestamp.isoformat(),
                    "notes": transaction_obj.notes,
                    "market_value": transaction_obj.market_value,
                }
                transactions.append(tx_dict)

            except Exception as e:
                logger.warning(
                    f"Failed to process transaction item {item.get('id', 'unknown')}: {e}"
                )
                continue

        logger.info(f"Loaded {len(transactions)} transactions from DynamoDB")

    except Exception as e:
        logger.exception(f"Failed to load transactions from DynamoDB: {e}")
        transactions = []

    if not transactions:
        logger.warning(f"No transactions found for portfolio {portfolio_id}")
        results = {
            "position_snapshots": {
                "generated_count": 0,
                "date_range": f"{start_date or 'N/A'} to {end_date or 'N/A'}",
                "message": "No transactions found",
            }
        }
    else:
        # Process transactions to generate position snapshots
        results = pipeline.process_transaction_series(
            transaction_data=[
                tx.to_dict() if hasattr(tx, "to_dict") else tx for tx in transactions
            ],
            portfolio_id=portfolio_id,
            user_id=user_id,
            end_date=end_date,
            synthetic_portfolio_id=synthetic_portfolio_id,
        )

    # Return results
    if is_http_request:
        return create_cors_response(
            200,
            {
                "success": True,
                "data": results,
                "message": f"Successfully processed position snapshots for portfolio {portfolio_id}",
            },
        )
    # Direct invocation - return simple response
    return {
        "status": "success",
        "message": f"Successfully processed position snapshots for portfolio {portfolio_id}",
        "data": results,
    }


# Utility functions for optimized Lambda operations
def get_table_name(table_type: str) -> str:
    """Get DynamoDB table name from environment or default."""
    table_mapping = {
        "position-snapshots": os.getenv(
            "POSITION_SNAPSHOTS_TABLE", "llm-investing-coach-dev-position-snapshot"
        ),
        "transactions": os.getenv(
            "TRANSACTIONS_TABLE", "llm-investing-coach-dev-transaction"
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

        # Special handling for GET /positions endpoint
        if http_method == "GET" and "/positions" in path:
            action = query_params.get("action", "get_snapshots")
            body = {
                "action": action,
                "portfolio_id": query_params.get("portfolio_id", "demo_1_portfolio_1"),
                "user_id": query_params.get("user_id", "demo_user_1"),
                "start_date": query_params.get("start_date"),
                "end_date": query_params.get("end_date"),
                "ticker": query_params.get("ticker"),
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
