#!/usr/bin/env python3
"""
AWS Lambda handler for Portfolio Commentary generation.

Key Performance Optimizations:
1. Parallel data fetching using asyncio
2. Reduced DynamoDB payload with ProjectionExpression
3. Connection pooling and table caching
4. Batch operations where possible
5. query patterns
6. Memory-efficient data processing
"""

import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

import boto3
from boto3.dynamodb.conditions import Key
from pydantic import BaseModel, Field

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Initialize AWS clients with connection pooling
dynamodb = boto3.resource(
    "dynamodb",
    config=boto3.session.Config(
        max_pool_connections=50,  # Increase connection pool
        retries={"max_attempts": 3},
    ),
)
bedrock_runtime = boto3.client("bedrock-runtime", region_name="us-east-1")

# Cache DynamoDB tables to avoid repeated table object creation
_table_cache = {}


def get_dynamodb_table(table_name: str):
    """Get cached DynamoDB table instance with connection pooling."""
    if table_name not in _table_cache:
        _table_cache[table_name] = dynamodb.Table(table_name)
    return _table_cache[table_name]


# Pre-initialize commonly used tables
PORTFOLIO_SNAPSHOTS_TABLE = get_dynamodb_table(
    "llm-investing-coach-dev-portfolio-snapshots"
)
POSITION_SNAPSHOTS_TABLE = get_dynamodb_table(
    "llm-investing-coach-dev-position-snapshots"
)
PORTFOLIOS_TABLE = get_dynamodb_table("llm-investing-coach-dev-portfolios")

# Global Constant
NUM_POSITIONS = 3

# Thread pool for parallel operations
executor = ThreadPoolExecutor(max_workers=10)


def get_latest_portfolio(portfolio_id: str) -> dict[str, Any] | None:
    """
    Get latest portfolio with minimal data transfer.

    Optimizations:
    1. ProjectionExpression to fetch only needed fields
    2. Direct table access without pipeline overhead
    3. Efficient error handling
    """
    try:
        logger.info(f"Retrieving portfolio data for {portfolio_id}")

        # Use ProjectionExpression to fetch only essential fields
        response = PORTFOLIOS_TABLE.get_item(
            Key={"portfolio_id": portfolio_id},
            ProjectionExpression="""
                portfolio_id, trading_date, user_id, #name, description,
                tickers, position_weights, position_active_weights, number_of_positions,
                cash_balance, total_market_value, total_invested,
                realized_gains, realized_losses, unrealized_gains, unrealized_losses,
                daily_return, cumulative_return, active_weight, tracking_error,
                overweight_daily_return, overweight_cumulative_return,
                underweight_daily_return, underweight_cumulative_return
            """,
            ExpressionAttributeNames={
                "#name": "name"  # 'name' is a reserved keyword
            },
        )

        item = response.get("Item")
        if not item:
            logger.error(f"Portfolio not found: {portfolio_id}")
            return None

        # Convert Decimal to float efficiently
        portfolio_data = {}
        for key, value in item.items():
            if isinstance(value, Decimal):
                portfolio_data[key] = float(value)
            elif isinstance(value, dict):
                # Handle nested dictionaries (like position_weights)
                portfolio_data[key] = {
                    k: float(v) if isinstance(v, Decimal) else v
                    for k, v in value.items()
                }
            else:
                portfolio_data[key] = value

        # Convert datetime to ISO string
        if "trading_date" in portfolio_data:
            if isinstance(portfolio_data["trading_date"], datetime):
                portfolio_data["trading_date"] = portfolio_data[
                    "trading_date"
                ].isoformat()

        logger.info(f"Retrieved portfolio data with {len(portfolio_data)} fields")
        return portfolio_data

    except Exception as e:
        logger.exception(f"portfolio retrieval error: {e}")
        return None


def get_position_snapshots(portfolio_id: str, limit: int = 10) -> dict[str, Any]:
    """
    Get position snapshots with parallel processing and minimal data transfer.

    Optimizations:
    1. ProjectionExpression for essential fields only
    2. Limit results to most recent positions
    3. Efficient data processing
    4. Reduced memory footprint
    """
    try:
        logger.info(f"Retrieving position snapshots for {portfolio_id}")

        # Query with projection and limit
        response = POSITION_SNAPSHOTS_TABLE.query(
            IndexName="portfolio-date-index",
            KeyConditionExpression=Key("portfolio_id").eq(portfolio_id),
            ProjectionExpression="""
                portfolio_id, ticker, trading_date, market_value,
                daily_return, cumulative_return, active_weight,
                position_weight, unrealized_gain_loss
            """,
            ScanIndexForward=False,  # Most recent first
            Limit=limit,
        )

        items = response.get("Items", [])

        if not items:
            logger.warning(f"No position snapshots found for portfolio: {portfolio_id}")
            return {}

        # Group by trading date efficiently
        positions_by_date = {}
        processed_count = 0

        for item in items:
            if processed_count >= limit:
                break

            trading_date = item["trading_date"]
            if isinstance(trading_date, datetime):
                trading_date = trading_date.strftime("%Y-%m-%d")

            if trading_date not in positions_by_date:
                positions_by_date[trading_date] = []
                processed_count += 1

            # Convert Decimals efficiently
            position_data = {
                "ticker": item["ticker"],
                "market_value": float(item.get("market_value", 0)),
                "daily_return": float(item.get("daily_return", 0)),
                "cumulative_return": float(item.get("cumulative_return", 0)),
                "active_weight": float(item.get("active_weight", 0)),
                "position_weight": float(item.get("position_weight", 0)),
                "unrealized_gain_loss": float(item.get("unrealized_gain_loss", 0)),
            }

            positions_by_date[trading_date].append(position_data)

        logger.info(
            f"Processed {len(positions_by_date)} trading dates with position data"
        )
        return positions_by_date

    except Exception as e:
        logger.exception(f"position snapshots retrieval error: {e}")
        return {}


async def get_portfolio_data_parallel(
    portfolio_id: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Fetch portfolio and position data in parallel using asyncio.

    This reduces total latency by running both DynamoDB queries simultaneously.
    """
    loop = asyncio.get_event_loop()

    # Run both operations in parallel
    portfolio_task = loop.run_in_executor(executor, get_latest_portfolio, portfolio_id)
    positions_task = loop.run_in_executor(
        executor, get_position_snapshots, portfolio_id, 5
    )

    # Wait for both to complete
    portfolio_data, positions_data = await asyncio.gather(
        portfolio_task, positions_task
    )

    return portfolio_data, positions_data


def handle_portfolio_comment(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """Generate portfolio commentary with parallel data fetching."""
    try:
        # Validate required fields
        if "portfolio_id" not in body:
            return create_cors_response(
                400, {"success": False, "error": "Missing required field: portfolio_id"}
            )

        portfolio_id = body["portfolio_id"]
        commentary_type = body.get("commentary_type", "brief")

        logger.info(
            f"Generating {commentary_type} commentary for portfolio {portfolio_id}"
        )

        # OPTIMIZATION: Fetch data in parallel
        try:
            portfolio_data, positions_data = asyncio.run(
                get_portfolio_data_parallel(portfolio_id)
            )
        except Exception as e:
            logger.exception(f"Parallel data fetch failed: {e}")
            # Fallback to sequential fetch
            portfolio_data = get_latest_portfolio(portfolio_id)
            positions_data = get_position_snapshots(portfolio_id, NUM_POSITIONS)

        # Validate data
        if not portfolio_data:
            return create_cors_response(
                404, {"success": False, "error": f"Portfolio not found: {portfolio_id}"}
            )

        if not positions_data:
            logger.warning(f"No position data found for portfolio: {portfolio_id}")
            positions_data = {}

        # Generate commentary using data
        commentary = generate_portfolio_commentary(
            portfolio_data=portfolio_data,
            positions_data=positions_data,
            commentary_type=commentary_type,
        )

        # Return response
        if is_http_request:
            return create_cors_response(
                200,
                {
                    "success": True,
                    "data": {
                        "portfolio_id": portfolio_id,
                        "commentary_type": commentary_type,
                        "commentary": commentary,
                        "generated_at": datetime.now(UTC).isoformat(),
                    },
                    "message": f"portfolio commentary generated for {portfolio_id}",
                },
            )
        return {
            "status": "success",
            "data": {
                "portfolio_id": portfolio_id,
                "commentary_type": commentary_type,
                "commentary": commentary,
                "generated_at": datetime.now(UTC).isoformat(),
            },
        }

    except Exception as e:
        logger.error(f"commentary generation failed: {e!s}", exc_info=True)
        return create_cors_response(
            500,
            {
                "success": False,
                "error": "Failed to generate portfolio commentary",
                "details": str(e),
            },
        )


def handle_transaction_consult(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """Generate tranasction consultation with parallel data fetching."""
    try:
        # Validate required fields
        if not all(
            k in body for k in ("portfolio_id", "transaction_type", "ticker", "shares")
        ):
            return create_cors_response(
                400,
                {
                    "success": False,
                    "error": "Missing one of required fields: portfolio_id, transaction_type, ticker, shares",
                },
            )

        portfolio_id = body["portfolio_id"]
        transaction_type = body["transaction_type"]
        ticker = body["ticker"]
        shares = body["shares"]

        logger.info(f"Generating transaction consultation for portfolio {portfolio_id}")

        # OPTIMIZATION: Fetch data in parallel
        try:
            portfolio_data, positions_data = asyncio.run(
                get_portfolio_data_parallel(portfolio_id)
            )
        except Exception as e:
            logger.exception(f"Parallel data fetch failed: {e}")
            # Fallback to sequential fetch
            portfolio_data = get_latest_portfolio(portfolio_id)
            positions_data = get_position_snapshots(portfolio_id, NUM_POSITIONS)

        # Validate data
        if not portfolio_data:
            return create_cors_response(
                404, {"success": False, "error": f"Portfolio not found: {portfolio_id}"}
            )

        if not positions_data:
            logger.warning(f"No position data found for portfolio: {portfolio_id}")
            positions_data = {}

        # Generate commentary using data
        consult = generate_transaction_consultation(
            transaction_type=transaction_type,
            ticker=ticker,
            shares=shares,
            portfolio_data=portfolio_data,
            positions_data=positions_data,
        )

        # Return response
        if is_http_request:
            return create_cors_response(
                200,
                {
                    "success": True,
                    "data": {
                        "portfolio_id": portfolio_id,
                        "consult": consult,
                        "generated_at": datetime.now(UTC).isoformat(),
                    },
                    "message": f"portfolio commentary generated for {portfolio_id}",
                },
            )
        return {
            "status": "success",
            "data": {
                "portfolio_id": portfolio_id,
                "consult": consult,
                "generated_at": datetime.now(UTC).isoformat(),
            },
        }

    except Exception as e:
        logger.error(f"commentary generation failed: {e!s}", exc_info=True)
        return create_cors_response(
            500,
            {
                "success": False,
                "error": "Failed to generate portfolio commentary",
                "details": str(e),
            },
        )


def generate_portfolio_commentary(
    portfolio_data: dict[str, Any],
    positions_data: dict[str, Any],
    commentary_type: str = "brief",
) -> dict[str, Any]:
    """Generate daily portfolio commentary and insight."""
    try:
        # Create portfolio summary
        portfolio_summary = format_portfolio_summary(portfolio_data)

        # Create positions summary
        positions_summary = format_positions_summary(positions_data)

        # Create prompt based on commentary type
        if commentary_type == "detailed":
            prompt = create_detailed_commentary_prompt(
                portfolio_summary, positions_summary
            )
        else:
            prompt = create_brief_commentary_prompt(
                portfolio_summary, positions_summary
            )

        # Bedrock API call with configuration
        messages = [
            {
                "role": "user",
                "content": [
                    {"text": prompt},
                    {"cachePoint": {"type": "default"}},  # Enable prompt caching
                ],
            },
            {"role": "assistant", "content": [{"text": "Response in json format"}]},
        ]

        tool_list = [
            {
                "toolSpec": {
                    "name": "response_output",
                    "description": "Generate portfolio commentary and insights",
                    "inputSchema": {"json": CoachCommentary.schema()},
                }
            }
        ]

        inference_config = {
            "maxTokens": 4096,  # Reduced for faster response
            "temperature": 0.2,  # Lower for more consistent output
        }

        # Make Bedrock API call
        api_response = bedrock_runtime.converse(
            modelId="arn:aws:bedrock:us-east-1:186165464766:inference-profile/us.amazon.nova-premier-v1:0",
            messages=messages,
            inferenceConfig=inference_config,
            toolConfig={
                "tools": tool_list,
                "toolChoice": {"tool": {"name": "response_output"}},
            },
        )

        response = api_response["output"]["message"]["content"][0]["toolUse"]["input"]

        logger.info(f"Generated commentary with {len(str(response))} characters")
        return response

    except Exception as e:
        logger.exception(f"commentary generation failed: {e!s}")
        return {"comment": f"Commentary generation failed: {e!s}", "insight": []}


def generate_transaction_consultation(
    transaction_type: str,
    ticker: str,
    shares: int,
    portfolio_data: dict[str, Any],
    positions_data: dict[str, Any],
) -> dict[str, Any]:
    """Generate commentary for transaction consultation."""
    try:
        # Create portfolio summary
        portfolio_summary = format_portfolio_summary(portfolio_data)

        # Create positions summary
        positions_summary = format_positions_summary(positions_data)

        # Create prompt
        prompt = create_transanction_consulting_prompt(
            transaction_type, ticker, shares, portfolio_summary, positions_summary
        )

        # Bedrock API call with configuration
        messages = [
            {
                "role": "user",
                "content": [
                    {"text": prompt},
                    {"cachePoint": {"type": "default"}},  # Enable prompt caching
                ],
            },
            {"role": "assistant", "content": [{"text": "Response in json format"}]},
        ]

        tool_list = [
            {
                "toolSpec": {
                    "name": "response_output",
                    "description": "Generate portfolio commentary and insights",
                    "inputSchema": {"json": CoachTransactionConsulting.schema()},
                }
            }
        ]

        inference_config = {
            "maxTokens": 4096,  # Reduced for faster response
            "temperature": 0.2,  # Lower for more consistent output
        }

        # Make Bedrock API call
        api_response = bedrock_runtime.converse(
            modelId="arn:aws:bedrock:us-east-1:186165464766:inference-profile/us.amazon.nova-premier-v1:0",
            messages=messages,
            inferenceConfig=inference_config,
            toolConfig={
                "tools": tool_list,
                "toolChoice": {"tool": {"name": "response_output"}},
            },
        )

        response = api_response["output"]["message"]["content"][0]["toolUse"]["input"]

        logger.info(f"Generated commentary with {len(str(response))} characters")
        return response

    except Exception as e:
        logger.exception(f"commentary generation failed: {e!s}")
        return {"comment": f"Commentary generation failed: {e!s}", "insight": []}


def format_portfolio_summary(portfolio_data: dict[str, Any]) -> str:
    """Format portfolio data efficiently."""
    try:
        # Extract key metrics only
        key_metrics = {
            "portfolio_id": portfolio_data.get("portfolio_id"),
            "trading_date": portfolio_data.get("trading_date"),
            "total_market_value": portfolio_data.get("total_market_value"),
            "daily_return": portfolio_data.get("daily_return"),
            "cumulative_return": portfolio_data.get("cumulative_return"),
            "number_of_positions": portfolio_data.get("number_of_positions"),
            "cash_balance": portfolio_data.get("cash_balance"),
            "active_weight": portfolio_data.get("active_weight"),
            "overweight_daily_return": portfolio_data.get("overweight_daily_return"),
            "underweight_daily_return": portfolio_data.get("underweight_daily_return"),
        }

        return f"Portfolio Metrics: {json.dumps(key_metrics, default=str)}"

    except Exception as e:
        logger.exception(f"Error formatting portfolio summary: {e!s}")
        return "Portfolio data unavailable"


def format_positions_summary(positions_data: dict[str, Any]) -> str:
    """Format positions data efficiently."""
    try:
        if not positions_data:
            return "No position data available"

        # Get most recent date's positions
        latest_date = max(positions_data.keys()) if positions_data else None
        if not latest_date:
            return "No recent position data"

        latest_positions = positions_data[latest_date]

        # Sort by market value and take top positions
        top_positions = sorted(
            latest_positions, key=lambda x: abs(x.get("market_value", 0)), reverse=True
        )[:10]  # Top 10 positions only

        return (
            f"Top Positions ({latest_date}): {json.dumps(top_positions, default=str)}"
        )

    except Exception as e:
        logger.exception(f"Error formatting positions summary: {e!s}")
        return "Position data unavailable"


def create_brief_commentary_prompt(
    portfolio_summary: str, positions_summary: str
) -> str:
    """Create brief commentary prompt."""
    return f"""Senior portfolio manager briefing (3-5 bullets):

Portfolio: {portfolio_summary}
Positions: {positions_summary}

Provide concise professional commentary covering performance, key positions, and strategic observations."""


def create_detailed_commentary_prompt(
    portfolio_summary: str, positions_summary: str
) -> str:
    """Create prompt for detailed portfolio commentary."""
    return """your_prompt"""


def create_transanction_consulting_prompt(
    transaction_type: str,
    ticker: str,
    shares: int,
    portfolio_summary: str,
    positions_summary: str,
) -> str:
    return """your_prompt"""


def create_cors_response(status_code: int, body: dict[str, Any]) -> dict[str, Any]:
    """Create CORS-enabled HTTP response."""
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Authorization, X-API-Key",
        },
        "body": json.dumps(body, default=str),
    }


# Pydantic models (same as original)
class CoachInsight(BaseModel):
    category: Literal["buy", "sell", "sizing", "market"] = Field(
        ..., description="Category of Insight"
    )
    title: str = Field(..., description="Title of Insight")
    description: str = Field(..., description="Description of Insight")
    confidence: Literal["high", "medium", "low"] = Field(
        ..., description="Confidence level"
    )


class CoachCommentary(BaseModel):
    comment: str = Field(..., description="Portfolio commentary with HTML formatting")
    insight: list[CoachInsight] = Field(..., description="List of actionable insights")


class CoachTransactionConsulting(BaseModel):
    category: Literal["encouraging", "prudent", "cautious"] = Field(
        ..., description="Category of consultation feedback"
    )
    description: str = Field(..., description="Description of consultation feedback")
    confidence: Literal["high", "medium", "low"] = Field(
        ..., description="Confidence level"
    )


def lambda_handler(event, context):
    """
    AWS Lambda entry point with performance improvements.
    """
    try:
        logger.info(f"handler processing: {event.get('httpMethod', 'DIRECT')}")

        # Handle CORS preflight
        if event.get("httpMethod") == "OPTIONS":
            return create_cors_response(200, {"message": "CORS preflight"})

        # Parse request
        body, action, is_http_request = parse_lambda_event(event)

        if not action:
            return create_cors_response(
                400, {"success": False, "error": "Missing required field: action"}
            )

        # Route to handler
        if action == "portfolio_comment":
            return handle_portfolio_comment(body, is_http_request)
        if action == "transaction_consult":
            return handle_transaction_consult(body, is_http_request)
        return create_cors_response(
            400, {"success": False, "error": f"Unknown action: {action}"}
        )

    except Exception as e:
        logger.exception(f"Lambda handler error: {e}")
        return create_cors_response(500, {"success": False, "error": str(e)})


def parse_lambda_event(
    event: dict[str, Any],
) -> tuple[dict[str, Any], str | None, bool]:
    """Parse Lambda event efficiently."""
    if not event or not isinstance(event, dict):
        return {}, None, False

    # HTTP API Gateway event
    if "httpMethod" in event:
        query_params = event.get("queryStringParameters") or {}

        if event.get("httpMethod") == "GET" and query_params:
            action = query_params.get("action")
            body = dict(query_params)
            body["action"] = action
        else:
            body_str = event.get("body", "{}")
            if isinstance(body_str, str) and body_str:
                try:
                    body = json.loads(body_str)
                except json.JSONDecodeError:
                    body = {}
            else:
                body = body_str if body_str else {}
            action = body.get("action")
        return body, action, True

    # Direct invocation
    body = event
    action = event.get("action")
    return body, action, False


if __name__ == "__main__":
    # Test handler
    test_event = {
        "action": "portfolio_comment",
        "portfolio_id": "demo_1_portfolio_1",
        "commentary_type": "detailed",
    }

    result = lambda_handler(test_event, None)
