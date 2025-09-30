#!/usr/bin/env python3
"""
AWS Lambda handler for Demo Pipeline - Full end-to-end demo data processing.

This Lambda function chains together the entire pipeline:
1. Create synthetic portfolio (equal weighted)
2. Process transactions through position pipeline
3. Generate portfolio snapshots through portfolio pipeline
4. Store everything in DynamoDB with dual-table pattern
"""

import json
import logging
from datetime import UTC, date, datetime
from typing import Any

import boto3

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Import shared services
try:
    from shared.domain.portfolio import Portfolio, Transaction
    from shared.domain.synthetic_portfolio import (
        SyntheticPortfolio,
        SyntheticPortfolioSnapshot,
    )
    from shared.domain.value_objects import TransactionType
    from shared.services.portfolio_pipeline import PortfolioPipeline
    from shared.services.synthetic_portfolio_pipeline import (
        SyntheticPortfolioFactory,
        SyntheticPortfolioService,
    )
    from shared.utils.dynamodb_utils import DynamoDBSerializer
except ImportError:
    # Fallback for Lambda layer imports
    from portfolio import Transaction
    from portfolio_pipeline import PortfolioPipeline
    from synthetic_portfolio_pipeline import (
        SyntheticPortfolioFactory,
        SyntheticPortfolioService,
    )

# Initialize AWS clients
dynamodb = boto3.resource("dynamodb")

# Initialize services
synthetic_factory = SyntheticPortfolioFactory()
synthetic_service = SyntheticPortfolioService(factory=synthetic_factory)
portfolio_pipeline = PortfolioPipeline(logger=logger)


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """
    Main Lambda handler for demo pipeline operations.

    Supported actions:
    - run_full_demo_pipeline: Run complete demo pipeline with transactions
    - health_check: Check service health

    Args:
        event: Lambda event containing action and parameters
        context: Lambda context object

    Returns:
        HTTP response with results or error
    """
    try:
        logger.info(
            f"Processing demo pipeline request: {event.get('httpMethod', 'DIRECT')} {event.get('path', 'N/A')}"
        )

        # Handle CORS preflight
        if event.get("httpMethod") == "OPTIONS":
            return create_cors_response(200, {"message": "CORS preflight"})

        # Parse request body - handle both HTTP API Gateway and direct invocation
        if "httpMethod" in event:
            # HTTP API Gateway event
            http_method = event.get("httpMethod", "")
            path = event.get("path", "")

            # Special handling for GET /health endpoint
            if http_method == "GET" and "/health" in path:
                action = "health_check"
                body = {"action": "health_check"}
            else:
                # Parse body for other requests
                body_str = event.get("body", "{}")
                if isinstance(body_str, str) and body_str:
                    body = json.loads(body_str)
                else:
                    body = body_str if body_str else {}
                action = body.get("action")
        else:
            # Direct Lambda invocation
            if "body" in event and isinstance(event["body"], dict):
                body = event["body"]
            else:
                body = event
            action = body.get("action")

        if not action:
            logger.error(f"Missing action field. Event: {event}")
            logger.error(f"Body: {body}")
            msg = "Missing required field: action"
            raise ValueError(msg)

        # Determine if this is an HTTP request or direct invocation
        is_http_request = "httpMethod" in event

        # Route to appropriate handler
        if action == "run_full_demo_pipeline":
            return handle_run_full_demo_pipeline(body, is_http_request)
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


def handle_run_full_demo_pipeline(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle full demo pipeline execution - Production ready with real Lambda handler calls.

    Args:
        body: Request body containing pipeline parameters
        is_http_request: Whether this is an HTTP request

    Returns:
        Response dictionary
    """
    try:
        # Extract required parameters
        user_id = body.get("user_id")
        portfolio_id = body.get("portfolio_id")
        synthetic_portfolio_id = body.get("synthetic_portfolio_id")
        tickers = body.get("tickers")
        transactions = body.get("transactions")
        extend_to_current_date = body.get(
            "extend_to_current_date", True
        )  # Default to True for backward compatibility

        # Validate required fields
        required_fields = [
            "user_id",
            "portfolio_id",
            "synthetic_portfolio_id",
            "tickers",
            "transactions",
        ]
        for field in required_fields:
            if not body.get(field):
                msg = f"Missing required field: {field}"
                raise ValueError(msg)

        logger.info(
            f"Running production demo pipeline for user {user_id}, portfolio {portfolio_id}"
        )
        logger.info(
            f"Processing {len(transactions)} transactions for tickers: {tickers}"
        )

        # Extract transaction dates early for date range calculation
        transaction_dates = set()
        for transaction in transactions:
            timestamp = transaction.get("timestamp", "")
            if timestamp:
                try:
                    # Parse timestamp and extract date
                    dt = datetime.fromisoformat(timestamp)
                    trading_date = dt.strftime("%Y-%m-%d")
                    transaction_dates.add(trading_date)
                except Exception:
                    logger.warning(f"Invalid timestamp format: {timestamp}")

        if not transaction_dates:
            msg = "No valid transaction dates found"
            raise Exception(msg)

        # Calculate date range for the entire pipeline
        start_date = min(transaction_dates)
        original_end_date = max(transaction_dates)

        # Determine final end date based on extend_to_current_date parameter
        if extend_to_current_date:
            # Extend end date to latest available market data (today or last trading day)
            today = date.today()
            # Use today as end date to capture latest market performance
            end_date_obj = datetime.combine(today, datetime.min.time())
            extended_end_date = end_date_obj.strftime("%Y-%m-%d")
            logger.info(f"Transaction date range: {start_date} to {original_end_date}")
            logger.info(
                f"Extended synthetic portfolio date range to: {extended_end_date} for latest market data"
            )
        else:
            # Use only transaction date range
            extended_end_date = original_end_date
            logger.info(
                f"Using transaction date range only: {start_date} to {extended_end_date}"
            )

        results = {}
        lambda_client = boto3.client("lambda")

        # Step 1: Process transactions first (needed for dynamic synthetic portfolio creation)
        logger.info("Step 1: Processing transactions...")

        # Process transactions from demo data
        processed_transactions = []
        transactions_table = dynamodb.Table("llm-investing-coach-dev-transaction")

        for transaction in transactions:
            try:
                # Create Transaction object for proper validation and formatting
                tx_obj = Transaction(
                    id=transaction["id"],  # Use 'id' not 'transaction_id'
                    user_id=transaction["user_id"],
                    portfolio_id=transaction["portfolio_id"],
                    type=TransactionType(transaction["type"]),  # Convert string to enum
                    ticker=transaction["ticker"],
                    shares=float(transaction["shares"]),
                    price=float(transaction["price"]),
                    timestamp=datetime.fromisoformat(transaction["timestamp"]),
                    notes=transaction.get("notes", ""),
                )

                # Convert to DynamoDB format using the model's method
                tx_item = tx_obj.to_dynamodb_item()

                # Convert floats to Decimals for DynamoDB
                serializer = DynamoDBSerializer()
                tx_item = serializer.convert_floats_to_decimal(tx_item)

                # Store in DynamoDB
                transactions_table.put_item(Item=tx_item)
                processed_transactions.append(transaction)

            except Exception as e:
                logger.exception(
                    f"Failed to process transaction {transaction.get('id', 'unknown')}: {e}"
                )

        logger.info(f"✓ Processed {len(processed_transactions)} transactions")
        results["transactions"] = {
            "processed": len(processed_transactions),
            "failed": len(transactions) - len(processed_transactions),
        }

        # Step 2: Create dynamic synthetic portfolio using transaction data
        logger.info("Step 2: Creating dynamic synthetic portfolio...")

        synthetic_payload = {
            "action": "create_daily_snapshots",
            "portfolio_id": portfolio_id,
            "user_id": user_id,
            "synthetic_portfolio_id": synthetic_portfolio_id,
            "creation_method": "equal_weighted",
            "tickers": tickers,
            "start_date": start_date,
            "latest_date": extended_end_date,
        }

        response = lambda_client.invoke(
            FunctionName="llm-investing-coach-dev-synthetic-portfolio-pipeline",
            InvocationType="RequestResponse",
            Payload=json.dumps(synthetic_payload),
        )

        synthetic_result = json.loads(response["Payload"].read())
        if synthetic_result.get("status") != "success":
            msg = f"Synthetic portfolio creation failed: {synthetic_result.get('error', 'Unknown error')}"
            raise Exception(msg)

        # Update the synthetic portfolio ID to match our desired ID
        created_synthetic_id = synthetic_result["data"]["synthetic_portfolio_id"]

        # Update the synthetic portfolio with our desired ID
        synthetic_portfolios_table = dynamodb.Table(
            "llm-investing-coach-dev-synthetic-portfolios"
        )

        # Get the created portfolio
        response = synthetic_portfolios_table.get_item(
            Key={"synthetic_portfolio_id": created_synthetic_id}
        )
        if "Item" in response:
            item = response["Item"]
            # Delete old item
            synthetic_portfolios_table.delete_item(
                Key={"synthetic_portfolio_id": created_synthetic_id}
            )
            # Create new item with desired ID
            item["synthetic_portfolio_id"] = synthetic_portfolio_id
            synthetic_portfolios_table.put_item(Item=item)

        results["synthetic_portfolio"] = {
            "synthetic_portfolio_id": synthetic_portfolio_id,
            "original_id": created_synthetic_id,
            "target_allocations": synthetic_result["data"]["target_allocations"],
            "tickers": synthetic_result["data"].get("tickers", []),
            "number_of_positions": synthetic_result["data"].get(
                "number_of_positions", 0
            ),
        }

        logger.info(f"✓ Created synthetic portfolio: {synthetic_portfolio_id}")

        # Step 3: Run position pipeline via Lambda handler
        logger.info("Step 3: Running position pipeline via Lambda handler...")

        position_payload = {
            "action": "process_position_snapshots",
            "portfolio_id": portfolio_id,
            "user_id": user_id,
            "start_date": start_date,
            "end_date": extended_end_date,
            "synthetic_portfolio_id": synthetic_portfolio_id,
        }

        response = lambda_client.invoke(
            FunctionName="llm-investing-coach-dev-position-pipeline",
            InvocationType="RequestResponse",
            Payload=json.dumps(position_payload),
        )

        position_result = json.loads(response["Payload"].read())
        logger.info(
            f"Position pipeline response: {json.dumps(position_result, default=str)}"
        )

        if position_result.get("status") != "success":
            error_msg = position_result.get("error", "Unknown error")
            logger.error(f"Position pipeline failed with response: {position_result}")
            msg = f"Position pipeline failed: {error_msg}"
            raise Exception(msg)

        results["position_pipeline"] = position_result["data"]
        logger.info(
            f"✓ Position pipeline completed: {position_result['data'].get('snapshots', {}).get('generated', 0)} snapshots"
        )

        # Step 4: Run portfolio pipeline via Lambda handler
        logger.info("Step 4: Running portfolio pipeline via Lambda handler...")

        portfolio_payload = {
            "action": "process_portfolio_snapshots",
            "portfolio_id": portfolio_id,
            "user_id": user_id,
            "start_date": start_date,
            "end_date": extended_end_date,
            "synthetic_portfolio_id": synthetic_portfolio_id,
        }

        response = lambda_client.invoke(
            FunctionName="llm-investing-coach-dev-portfolio-pipeline",
            InvocationType="RequestResponse",
            Payload=json.dumps(portfolio_payload),
        )

        portfolio_result = json.loads(response["Payload"].read())
        logger.info(
            f"Portfolio pipeline response: {json.dumps(portfolio_result, default=str)}"
        )

        if portfolio_result.get("status") != "success":
            error_msg = portfolio_result.get("error", "Unknown error")
            logger.error(f"Portfolio pipeline failed with response: {portfolio_result}")
            msg = f"Portfolio pipeline failed: {error_msg}"
            raise Exception(msg)

        results["portfolio_pipeline"] = portfolio_result["data"]
        logger.info(
            f"✓ Portfolio pipeline completed: {portfolio_result['data'].get('portfolio_snapshots', {}).get('generated_count', 0)} snapshots"
        )

        # Summary
        results["summary"] = {
            "pipeline_status": "completed",
            "user_id": user_id,
            "portfolio_id": portfolio_id,
            "synthetic_portfolio_id": synthetic_portfolio_id,
            "processing_timestamp": datetime.now(UTC).isoformat(),
            "date_range": f"{start_date} to {extended_end_date}",
            "steps_completed": [
                "synthetic_portfolio_creation",
                "transaction_processing",
                "position_pipeline",
                "portfolio_pipeline",
                "synthetic_snapshot_creation",
            ],
        }

        logger.info("✓ Full production demo pipeline completed successfully")

        # Return response
        if is_http_request:
            return create_cors_response(
                200,
                {
                    "success": True,
                    "data": results,
                    "message": f"Successfully completed full demo pipeline for {portfolio_id}",
                },
            )
        return {
            "status": "success",
            "message": f"Successfully completed full demo pipeline for {portfolio_id}",
            "data": results,
        }

    except Exception as e:
        logger.exception(f"Demo pipeline execution error: {e}")
        if is_http_request:
            return create_cors_response(
                500,
                {
                    "success": False,
                    "error": str(e),
                    "message": "Demo pipeline execution failed",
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
        "service": "demo-pipeline-handler",
        "status": "healthy",
        "version": "1.0.0",
        "capabilities": ["run_full_demo_pipeline", "health_check"],
    }

    if is_http_request:
        return create_cors_response(
            200, {"success": True, "data": health_data, "message": "Service is healthy"}
        )
    return {"status": "success", "data": health_data, "message": "Service is healthy"}


def create_cors_response(status_code: int, body: Any) -> dict[str, Any]:
    """Create CORS-enabled HTTP response."""
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token",
            "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
        },
        "body": json.dumps(body, default=str),
    }
