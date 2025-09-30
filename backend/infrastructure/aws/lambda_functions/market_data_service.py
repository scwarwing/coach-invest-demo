#!/usr/bin/env python3
"""
AWS Lambda handler for Market Data Service operations.

This Lambda function provides REST API endpoints for retrieving market data,
current prices, and historical data with caching and performance optimizations.

🔒 AUTHENTICATION: Protected by AWS API Gateway API Keys
📊 PAGINATION: Uses shared DynamoDB pagination utilities for unlimited data retrieval
⚡ PERFORMANCE: Optimized with connection pooling, caching, and efficient queries
💰 REAL DATA ONLY: Never returns fallback prices - ensures data integrity
"""

import json
import logging
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import boto3

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Import shared services
try:
    from shared.utils.dynamodb_utils import paginated_query, paginated_scan
except ImportError:
    # Fallback for Lambda layer imports
    pass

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


# Initialize market service (lazy loading pattern for optimal Lambda cold start)
_market_service = None


def get_market_service():
    """Get cached market service instance."""
    global _market_service
    if _market_service is None:
        try:
            # Import from Lambda layer
            from shared.services.market_data import LambdaMarketDataService

            _market_service = LambdaMarketDataService(
                get_table_name("market-data"), logger
            )
        except ImportError:
            try:
                # Fallback for Lambda layer imports
                from market_data import LambdaMarketDataService

                _market_service = LambdaMarketDataService(
                    get_table_name("market-data"), logger
                )
            except ImportError:
                # No market service available
                logger.warning(
                    "LambdaMarketDataService not available - using direct yfinance fallback"
                )
                _market_service = None
    return _market_service


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """
    Main Lambda handler for market data service operations.

    🔒 AUTHENTICATION: Protected by AWS API Gateway API Keys

    Supported actions:
    - health_check: Check service status and yfinance connectivity
    - get_current_prices: Get current prices (REAL DATA ONLY - no fallbacks)
    - get_historical_data: Get historical data with DynamoDB caching
    - get_portfolio_market_data: Get market data for portfolio tickers
    - get_market_data: General market data endpoint for GET requests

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
        if action == "health_check":
            return handle_health_check(is_http_request)
        if action == "get_current_prices":
            return handle_get_current_prices(body, is_http_request)
        if action == "get_historical_data":
            return handle_get_historical_data(body, is_http_request)
        if action == "get_portfolio_market_data":
            return handle_get_portfolio_market_data(body, is_http_request)
        if action == "get_market_data":
            return handle_get_market_data(body, is_http_request)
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


def handle_health_check(is_http_request: bool = True) -> dict[str, Any]:
    """
    Handle health check request with yfinance connectivity test.

    Args:
        is_http_request: Whether this is an HTTP request

    Returns:
        Health check response
    """
    try:
        # Test market service health
        test_ticker = "AAPL"
        yf_working = False
        test_price = None

        market_service = get_market_service()
        if market_service:
            try:
                test_price = market_service.fetch_price_with_retry(
                    test_ticker, max_retries=1
                )
                yf_working = test_price and test_price > 0
                logger.info(
                    f"Market service health check passed: {test_ticker} @ ${test_price}"
                )
            except Exception as e:
                logger.warning(f"Market service health check failed: {e}")
        else:
            logger.warning("Market service not available - using fallback health check")

        status = "healthy" if yf_working else "degraded"

        health_data = {
            "service": "market-data-service",
            "status": status,
            "version": "2.0.0",
            "yfinance_working": yf_working,
            "test_price": test_price,
            "features": {
                "unlimited_pagination": True,
                "api_key_auth": True,
                "connection_pooling": True,
                "real_data_only": True,
                "no_fallback_prices": True,
            },
            "capabilities": {
                "current_prices": yf_working,
                "historical_data": yf_working,
                "portfolio_data": yf_working,
                "dynamodb_caching": True,
                "auto_ingestion": yf_working,
            },
            "timestamp": datetime.now(UTC).isoformat(),
        }

        if is_http_request:
            return create_cors_response(
                200,
                {
                    "success": True,
                    "data": health_data,
                    "message": f"Service is {status}",
                },
            )
        return {
            "status": "success",
            "data": health_data,
            "message": f"Service is {status}",
        }

    except Exception as e:
        logger.exception(f"Health check failed: {e}")
        if is_http_request:
            return create_cors_response(
                500,
                {"success": False, "error": str(e), "message": "Health check failed"},
            )
        raise


def handle_get_current_prices(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle get current prices request - REAL DATA ONLY, NO FALLBACKS.

    Args:
        body: Request body containing tickers
        is_http_request: Whether this is an HTTP request

    Returns:
        Response with current prices or error if unavailable
    """
    try:
        # Extract tickers from request
        tickers = body.get("tickers", [])
        if isinstance(tickers, str):
            tickers = [t.strip() for t in tickers.split(",") if t.strip()]

        if not tickers:
            msg = "Missing required parameter: tickers"
            raise ValueError(msg)

        logger.info(f"Fetching current prices for {len(tickers)} tickers: {tickers}")

        # Fetch real prices - NO FALLBACKS
        prices = {}
        failed_tickers = []

        market_service = get_market_service()

        for ticker in tickers:
            try:
                if market_service:
                    # Use shared service if available
                    price = market_service.fetch_price_with_retry(ticker, max_retries=2)
                else:
                    # Fallback to direct yfinance
                    price = fetch_real_price_yfinance(ticker)

                if price and price > 0:
                    prices[ticker] = price
                    logger.info(f"Fetched {ticker}: ${price:.2f}")
                else:
                    failed_tickers.append(ticker)
                    logger.warning(f"No valid price data for {ticker}")

            except Exception as e:
                logger.warning(f"Failed to get price for {ticker}: {e}")
                failed_tickers.append(ticker)

        # Return results - fail if no prices available
        response_data = {
            "action": "get_current_prices",
            "tickers": tickers,
            "prices": prices,
            "count": len(prices),
            "data_source": "yfinance_real_data_only",
            "timestamp": datetime.now(UTC).isoformat(),
        }

        if failed_tickers:
            response_data["failed_tickers"] = failed_tickers
            response_data["partial_success"] = len(prices) > 0
            response_data["message"] = (
                f"Successfully fetched {len(prices)} prices, failed {len(failed_tickers)} (no fallback data)"
            )
        else:
            response_data["message"] = (
                f"Successfully fetched {len(prices)} current prices"
            )

        # Return 503 if no prices available (service unavailable)
        status_code = 200 if prices else 503

        if is_http_request:
            return create_cors_response(
                status_code,
                {
                    "success": len(prices) > 0,
                    "data": response_data,
                    "message": response_data["message"],
                },
            )
        return {
            "status": "success" if prices else "error",
            "data": response_data,
            "message": response_data["message"],
        }

    except Exception as e:
        logger.exception(f"Error fetching current prices: {e}")
        if is_http_request:
            return create_cors_response(
                400,
                {
                    "success": False,
                    "error": str(e),
                    "message": "Current prices retrieval failed",
                },
            )
        raise


def handle_get_historical_data(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle get historical data request with DynamoDB caching.

    Args:
        body: Request body containing ticker and date range
        is_http_request: Whether this is an HTTP request

    Returns:
        Response with historical data or error if unavailable
    """
    try:
        # Validate required fields
        validate_required_fields(body, ["ticker", "start_date", "end_date"])

        ticker = body["ticker"]
        start_date = body["start_date"]
        end_date = body["end_date"]

        logger.info(
            f"Fetching historical data for {ticker} from {start_date} to {end_date}"
        )

        # Try to get data from shared service first
        historical_data = {}
        data_source = "no_data_available"

        market_service = get_market_service()
        if market_service:
            try:
                historical_data = market_service.fetch_historical_data_lambda(
                    ticker, start_date, end_date
                )
                if historical_data:
                    data_source = "shared_service_with_cache"
            except Exception as e:
                logger.warning(f"Shared service failed for {ticker}: {e}")

        # Fallback to direct yfinance if shared service unavailable
        if not historical_data:
            try:
                import yfinance as yf

                stock = yf.Ticker(ticker)
                hist = stock.history(start=start_date, end=end_date)

                if not hist.empty:
                    historical_data = {}
                    for date, row in hist.iterrows():
                        date_str = date.strftime("%Y-%m-%d")
                        historical_data[date_str] = {
                            "open": float(row["Open"]),
                            "high": float(row["High"]),
                            "low": float(row["Low"]),
                            "close": float(row["Close"]),
                            "adj_close": float(row["Close"]),  # Use close as adj_close
                            "volume": int(row["Volume"]),
                        }
                    data_source = "yfinance_direct"

                    # Cache the data in DynamoDB for future requests
                    try:
                        ingest_historical_data_to_dynamodb(ticker, historical_data)
                        logger.info(
                            f"Cached {len(historical_data)} records for {ticker}"
                        )
                    except Exception as e:
                        logger.warning(f"Failed to cache data for {ticker}: {e}")

            except Exception as e:
                logger.warning(f"Direct yfinance failed for {ticker}: {e}")

        response_data = {
            "action": "get_historical_data",
            "ticker": ticker,
            "start_date": start_date,
            "end_date": end_date,
            "data": historical_data,
            "count": len(historical_data) if isinstance(historical_data, dict) else 0,
            "data_source": data_source,
            "timestamp": datetime.now(UTC).isoformat(),
            "message": f"Retrieved {len(historical_data) if isinstance(historical_data, dict) else 0} historical data points for {ticker}",
        }

        # Return 503 if no data available
        status_code = 200 if historical_data else 503

        if is_http_request:
            return create_cors_response(
                status_code,
                {
                    "success": bool(historical_data),
                    "data": response_data,
                    "message": response_data["message"],
                },
            )
        return {
            "status": "success" if historical_data else "error",
            "data": response_data,
            "message": response_data["message"],
        }

    except Exception as e:
        logger.exception(f"Error fetching historical data: {e}")
        if is_http_request:
            return create_cors_response(
                400,
                {
                    "success": False,
                    "error": str(e),
                    "message": "Historical data retrieval failed",
                },
            )
        raise


def handle_get_portfolio_market_data(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle portfolio market data request for multiple tickers.

    Args:
        body: Request body containing tickers and optional date
        is_http_request: Whether this is an HTTP request

    Returns:
        Response with portfolio market data
    """
    try:
        # Extract tickers from request
        tickers = body.get("tickers", [])
        if isinstance(tickers, str):
            tickers = [t.strip() for t in tickers.split(",") if t.strip()]

        date = body.get("date")  # Optional, defaults to current date

        if not tickers:
            msg = "Missing required parameter: tickers"
            raise ValueError(msg)

        logger.info(
            f"Fetching portfolio market data for {len(tickers)} tickers on {date or 'current date'}"
        )

        # Use shared service if available, otherwise fallback
        market_data = {}

        market_service = get_market_service()
        if market_service:
            try:
                market_data = market_service.get_portfolio_market_data_sync(
                    tickers, date
                )
            except Exception as e:
                logger.warning(f"Shared service failed for portfolio data: {e}")

        # Fallback to individual price fetching if shared service unavailable
        if not market_data:
            for ticker in tickers:
                try:
                    price = fetch_real_price_yfinance(ticker)
                    if price and price > 0:
                        market_data[ticker] = {
                            "current_price": price,
                            "date": date or datetime.now(UTC).strftime("%Y-%m-%d"),
                        }
                except Exception as e:
                    logger.warning(f"Failed to get portfolio data for {ticker}: {e}")

        response_data = {
            "action": "get_portfolio_market_data",
            "tickers": tickers,
            "date": date or datetime.now(UTC).strftime("%Y-%m-%d"),
            "market_data": market_data,
            "count": len(market_data),
            "timestamp": datetime.now(UTC).isoformat(),
            "message": f"Retrieved portfolio market data for {len(market_data)}/{len(tickers)} tickers",
        }

        # Return 503 if no data available
        status_code = 200 if market_data else 503

        if is_http_request:
            return create_cors_response(
                status_code,
                {
                    "success": bool(market_data),
                    "data": response_data,
                    "message": response_data["message"],
                },
            )
        return {
            "status": "success" if market_data else "error",
            "data": response_data,
            "message": response_data["message"],
        }

    except Exception as e:
        logger.exception(f"Error fetching portfolio market data: {e}")
        if is_http_request:
            return create_cors_response(
                400,
                {
                    "success": False,
                    "error": str(e),
                    "message": "Portfolio market data retrieval failed",
                },
            )
        raise


def handle_get_market_data(
    body: dict[str, Any], is_http_request: bool = True
) -> dict[str, Any]:
    """
    Handle general market data request for GET endpoint.

    Args:
        body: Request body containing optional tickers and parameters
        is_http_request: Whether this is an HTTP request

    Returns:
        Response with market data for requested or default tickers
    """
    try:
        # Extract tickers from request
        tickers = body.get("tickers", [])
        if isinstance(tickers, str):
            tickers = [t.strip() for t in tickers.split(",") if t.strip()]

        body.get("date")
        limit = safe_int_conversion(body.get("limit"), 0)

        # Default tickers if none provided
        if not tickers:
            tickers = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "NFLX"]

        # Apply limit if specified
        if limit > 0:
            tickers = tickers[:limit]

        logger.info(f"Fetching market data for {len(tickers)} tickers: {tickers}")

        # Get current prices for the tickers - REAL DATA ONLY
        prices = {}
        failed_tickers = []

        market_service = get_market_service()

        for ticker in tickers:
            try:
                if market_service:
                    price = market_service.fetch_price_with_retry(ticker, max_retries=2)
                else:
                    price = fetch_real_price_yfinance(ticker)

                if price and price > 0:
                    prices[ticker] = price
                else:
                    failed_tickers.append(ticker)
            except Exception as e:
                logger.warning(f"Failed to get price for {ticker}: {e}")
                failed_tickers.append(ticker)

        # Return results
        response_data = {
            "action": "get_market_data",
            "tickers": tickers,
            "prices": prices,
            "count": len(prices),
            "data_source": "yfinance_real_data_only",
            "timestamp": datetime.now(UTC).isoformat(),
        }

        if failed_tickers:
            response_data["failed_tickers"] = failed_tickers
            response_data["partial_success"] = len(prices) > 0
            response_data["message"] = (
                f"Successfully fetched {len(prices)} prices, failed {len(failed_tickers)} (no fallback data)"
            )
        else:
            response_data["message"] = (
                f"Successfully fetched {len(prices)} market prices"
            )

        # Return 503 if no prices available
        status_code = 200 if prices else 503

        if is_http_request:
            return create_cors_response(
                status_code,
                {
                    "success": len(prices) > 0,
                    "data": response_data,
                    "message": response_data["message"],
                },
            )
        return {
            "status": "success" if prices else "error",
            "data": response_data,
            "message": response_data["message"],
        }

    except Exception as e:
        logger.exception(f"Error fetching market data: {e}")
        if is_http_request:
            return create_cors_response(
                400,
                {
                    "success": False,
                    "error": str(e),
                    "message": "Market data retrieval failed",
                },
            )
        raise


# Utility functions for optimized Lambda operations
def get_table_name(table_type: str) -> str:
    """Get DynamoDB table name from environment or default."""
    table_mapping = {
        "market-data": os.getenv(
            "MARKET_DATA_TABLE", "llm-investing-coach-dev-market-data"
        )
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

        # Special handling for GET /market endpoint
        if http_method == "GET" and "/market" in path:
            action = query_params.get("action", "get_market_data")
            body = {
                "action": action,
                "tickers": query_params.get("tickers", "").split(",")
                if query_params.get("tickers")
                else [],
                "ticker": query_params.get("ticker"),
                "start_date": query_params.get("start_date"),
                "end_date": query_params.get("end_date"),
                "date": query_params.get("date"),
                "limit": safe_int_conversion(query_params.get("limit"), 0),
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


def convert_decimals_to_floats(obj: Any) -> Any:
    """Convert Decimal objects to float for JSON serialization."""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: convert_decimals_to_floats(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [convert_decimals_to_floats(item) for item in obj]
    return obj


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


def fetch_real_price_yfinance(ticker: str) -> float | None:
    """
    Fetch real current price from yfinance - NO FALLBACK PRICES.

    Returns None if data unavailable to maintain data integrity.
    """
    try:
        import yfinance as yf

        stock = yf.Ticker(ticker)
        info = stock.info

        # Try multiple price fields in order of preference
        price_fields = ["currentPrice", "regularMarketPrice", "previousClose"]
        for field in price_fields:
            if field in info and info[field] and info[field] > 0:
                return float(info[field])

        # If info doesn't work, try history
        hist = stock.history(period="1d")
        if not hist.empty and "Close" in hist.columns:
            return float(hist["Close"].iloc[-1])

        return None  # No valid price found

    except Exception as e:
        logger.warning(f"Failed to fetch price for {ticker}: {e}")
        return None


def ingest_historical_data_to_dynamodb(ticker: str, historical_data: dict) -> int:
    """Ingest historical data into DynamoDB for caching in replace mode."""

    success_count = 0
    table = get_dynamodb_table("market-data")

    logger.info(
        f"Ingesting {len(historical_data)} records for {ticker} into DynamoDB (replace mode)"
    )

    for date_str, data in historical_data.items():
        try:
            # Create DynamoDB item with current timestamp for replace mode
            item = {
                "ticker": ticker,
                "trading_date": date_str,
                "data_type": "historical",
                "open_price": Decimal(str(data.get("open", 0))),
                "high_price": Decimal(str(data.get("high", 0))),
                "low_price": Decimal(str(data.get("low", 0))),
                "close_price": Decimal(str(data.get("close", 0))),
                "adjusted_close": Decimal(
                    str(data.get("adj_close", data.get("close", 0)))
                ),
                "volume": Decimal(str(data.get("volume", 0))),
                "created_at": datetime.now(UTC).isoformat(),
                "updated_at": datetime.now(UTC).isoformat(),
                "ingestion_method": "auto_yfinance",
                "ttl": int((datetime.now(UTC) + timedelta(days=365)).timestamp()),
            }

            # Insert/Replace into DynamoDB (put_item automatically replaces if key exists)
            table.put_item(Item=item)
            success_count += 1

        except Exception as e:
            logger.warning(f"Failed to ingest record for {ticker} on {date_str}: {e!s}")

    logger.info(
        f"Successfully ingested {success_count}/{len(historical_data)} records for {ticker} (replace mode)"
    )
    return success_count
