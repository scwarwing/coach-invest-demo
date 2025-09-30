#!/usr/bin/env python3
"""
AWS Lambda handler for Synthetic Portfolio Pipeline operations.

Refactored for better Pythonic practices and optimization.
"""

import json
import logging
import os
import statistics
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from functools import lru_cache
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Import shared services
try:
    from shared.domain.synthetic_portfolio import (
        SyntheticPortfolio,
        SyntheticPortfolioSnapshot,
    )
    from shared.services.synthetic_portfolio_pipeline import (
        SyntheticPortfolioFactory,
        SyntheticPortfolioService,
    )
    from shared.utils.dynamodb_utils import (
        DynamoDBSerializer,
        paginated_query,
        paginated_scan,
    )
except ImportError:
    # Fallback for Lambda layer imports
    from dynamodb_utils import DynamoDBSerializer, paginated_query
    from synthetic_portfolio import SyntheticPortfolio, SyntheticPortfolioSnapshot
    from synthetic_portfolio_pipeline import (
        SyntheticPortfolioFactory,
        SyntheticPortfolioService,
    )


# Constants
ENVIRONMENT = os.getenv("ENVIRONMENT", "dev")
PROJECT_NAME = os.getenv("PROJECT_NAME", "llm-investing-coach")
VOLATILITY_WINDOW = 30
BATCH_SIZE = 25


@dataclass
class SnapshotRequest:
    """Data class for snapshot creation request."""

    user_id: str
    portfolio_id: str
    synthetic_portfolio_id: str
    start_date: str
    latest_date: str
    creation_method: str
    tickers: list[str]


@dataclass
class MarketDataPoint:
    """Data class for market data."""

    ticker: str
    trading_date: str
    closing_price: float


class ValidationError(Exception):
    """Custom validation error."""


class SyntheticPortfolioHandler:
    """Main handler class for synthetic portfolio operations."""

    def __init__(self) -> None:
        self.dynamodb = boto3.resource("dynamodb")
        self.serializer = DynamoDBSerializer()
        self._table_cache = {}
        self._factory = None
        self._service = None

    @lru_cache(maxsize=10)
    def get_table(self, table_type: str):
        """Get cached DynamoDB table with LRU cache."""
        table_name = f"{PROJECT_NAME}-{ENVIRONMENT}-{table_type}"
        if table_name not in self._table_cache:
            self._table_cache[table_name] = self.dynamodb.Table(table_name)
        return self._table_cache[table_name]

    @property
    def factory(self) -> SyntheticPortfolioFactory:
        """Lazy-loaded factory instance."""
        if self._factory is None:
            self._factory = SyntheticPortfolioFactory()
        return self._factory

    @property
    def service(self) -> SyntheticPortfolioService:
        """Lazy-loaded service instance."""
        if self._service is None:
            self._service = SyntheticPortfolioService(factory=self.factory)
        return self._service

    def validate_request(
        self, body: dict[str, Any], required_fields: list[str]
    ) -> None:
        """Validate request body has required fields."""
        missing_fields = [
            field
            for field in required_fields
            if field not in body or body[field] is None
        ]
        if missing_fields:
            msg = f"Missing required fields: {', '.join(missing_fields)}"
            raise ValidationError(msg)

    def parse_snapshot_request(self, body: dict[str, Any]) -> SnapshotRequest:
        """Parse and validate snapshot creation request."""
        required_fields = [
            "user_id",
            "portfolio_id",
            "synthetic_portfolio_id",
            "start_date",
            "latest_date",
            "creation_method",
            "tickers",
        ]
        self.validate_request(body, required_fields)

        return SnapshotRequest(
            user_id=body["user_id"],
            portfolio_id=body["portfolio_id"],
            synthetic_portfolio_id=body["synthetic_portfolio_id"],
            start_date=body["start_date"],
            latest_date=body["latest_date"],
            creation_method=body["creation_method"],
            tickers=body["tickers"],
        )

    def fetch_market_data(
        self, tickers: list[str], start_date: str, end_date: str
    ) -> dict[str, dict[str, float]]:
        """Fetch market data for tickers in date range."""
        market_data_table = self.get_table("market-data")
        all_market_data = {}

        for ticker in tickers:
            logger.info("Fetching market data for %s", ticker)

            try:
                response = market_data_table.query(
                    KeyConditionExpression="ticker = :ticker AND trading_date BETWEEN :start_date AND :end_date",
                    ExpressionAttributeValues={
                        ":ticker": ticker,
                        ":start_date": start_date,
                        ":end_date": end_date,
                    },
                    ScanIndexForward=True,
                )

                ticker_data = {
                    item["trading_date"]: float(item["close_price"])
                    for item in response.get("Items", [])
                    if "trading_date" in item and "close_price" in item
                }

                all_market_data[ticker] = ticker_data
                logger.info("Fetched %s price points for %s", len(ticker_data), ticker)

            except Exception as e:
                logger.exception("Error fetching market data for %s: %s", ticker, e)
                all_market_data[ticker] = {}

        return all_market_data

    def calculate_equal_weights(self, tickers: list[str]) -> dict[str, float]:
        """Calculate equal weight allocations."""
        weight = 1.0 / len(tickers)
        return dict.fromkeys(tickers, weight)

    def get_trading_dates(
        self, market_data: dict[str, dict[str, float]], start_date: str, end_date: str
    ) -> list[str]:
        """Extract and sort unique trading dates from market data."""
        all_dates = set()
        for ticker_data in market_data.values():
            all_dates.update(ticker_data.keys())

        return sorted([date for date in all_dates if start_date <= date <= end_date])

    def calculate_daily_return(
        self,
        current_prices: dict[str, float],
        previous_prices: dict[str, float],
        weights: dict[str, float],
    ) -> float:
        """Calculate portfolio daily return using weighted stock returns."""
        portfolio_return = 0.0

        for ticker, weight in weights.items():
            if ticker in current_prices and ticker in previous_prices:
                current_price = current_prices[ticker]
                previous_price = previous_prices[ticker]

                if previous_price > 0:
                    stock_return = (current_price - previous_price) / previous_price
                    portfolio_return += weight * stock_return

        return portfolio_return

    def calculate_volatility(self, daily_returns: list[float]) -> float:
        """Calculate volatility using 30-day rolling window."""
        if len(daily_returns) < VOLATILITY_WINDOW:
            return 0.0

        recent_returns = daily_returns[-VOLATILITY_WINDOW:]
        return statistics.stdev(recent_returns)

    def create_snapshot(
        self,
        request: SnapshotRequest,
        trading_date: str,
        daily_return: float,
        cumulative_return: float,
        volatility: float,
        target_allocations: dict[str, float],
    ) -> dict[str, Any]:
        """Create a single snapshot item for DynamoDB."""
        trading_datetime = datetime.fromisoformat(trading_date + "T00:00:00+00:00")

        snapshot = SyntheticPortfolioSnapshot(
            synthetic_portfolio_id=request.synthetic_portfolio_id,
            portfolio_id=request.portfolio_id,
            user_id=request.user_id,
            creation_method=request.creation_method,
            description=f"{request.creation_method} synthetic portfolio",
            strategy_rationale=f"Equal weight allocation across {len(request.tickers)} positions",
            target_position_weights=target_allocations,
            trading_date=trading_datetime,
            daily_return=daily_return,
            cumulative_return=cumulative_return,
            volatility=volatility,
            created_date=datetime.now(UTC),
            last_updated=datetime.now(UTC),
        )

        snapshot_item = snapshot.to_dynamodb_item()
        return self.serializer.convert_floats_to_decimal(snapshot_item)

    @contextmanager
    def batch_writer_context(self, table_name: str):
        """Context manager for batch writing to DynamoDB."""
        table = self.get_table(table_name)
        with table.batch_writer() as batch:
            yield batch

    def create_daily_snapshots(
        self, body: dict[str, Any], is_http_request: bool = True
    ) -> dict[str, Any]:
        """Create daily snapshots for synthetic portfolio across date range."""
        try:
            # Parse and validate request
            request = self.parse_snapshot_request(body)

            logger.info("Creating snapshots for %s", request.synthetic_portfolio_id)
            logger.info("Date range: %s to %s", request.start_date, request.latest_date)
            logger.info("Tickers: %s", request.tickers)

            # Fetch market data
            market_data = self.fetch_market_data(
                request.tickers, request.start_date, request.latest_date
            )

            # Check if we got any market data
            total_data_points = sum(
                len(ticker_data) for ticker_data in market_data.values()
            )
            logger.info("📊 MARKET DATA SUMMARY: %s total data points across %s tickers", total_data_points, len(market_data))

            for ticker, ticker_data in market_data.items():
                logger.info("  %s: %s data points", ticker, len(ticker_data))
                if len(ticker_data) > 0:
                    sample_dates = sorted(ticker_data.keys())[:3]
                    logger.info("    Sample dates: %s", sample_dates)

            if total_data_points == 0:
                logger.error("NO MARKET DATA FOUND for tickers %s in date range %s to %s", request.tickers, request.start_date, request.latest_date)

                # Return early with error
                return self._create_error_response(
                    is_http_request,
                    400,
                    f"No market data found for tickers {request.tickers}",
                    "Market data unavailable",
                )

            # Calculate allocations and get trading dates
            target_allocations = self.calculate_equal_weights(request.tickers)
            trading_dates = self.get_trading_dates(
                market_data, request.start_date, request.latest_date
            )

            logger.info("📅 TRADING DATES: %s dates found", len(trading_dates))
            if len(trading_dates) > 0:
                logger.info("  Date range: %s to %s", trading_dates[0], trading_dates[-1])
                logger.info("  Sample dates: %s", trading_dates[)
            else:
                logger.error("NO TRADING DATES FOUND in market data for date range %s to %s", request.start_date, request.latest_date)
                return self._create_error_response(
                    is_http_request,
                    400,
                    "No trading dates found in date range",
                    "No trading dates available",
                )

            logger.info("🎯 Target allocations: %s", target_allocations)

            # Process snapshots
            snapshots_to_write = []
            previous_cumulative_return = 0.0
            daily_returns_history = []

            for i, trading_date in enumerate(trading_dates):
                try:
                    # Get current prices
                    current_prices = {
                        ticker: market_data[ticker][trading_date]
                        for ticker in request.tickers
                        if ticker in market_data and trading_date in market_data[ticker]
                    }

                    if not current_prices:
                        logger.warning("No prices available for %s, skipping", trading_date)
                        continue

                    # Calculate returns
                    if i == 0:
                        # Inception snapshot
                        daily_return = 0.0
                        cumulative_return = 0.0
                    else:
                        # Get previous prices
                        previous_date = trading_dates[i - 1]
                        previous_prices = {
                            ticker: market_data[ticker][previous_date]
                            for ticker in request.tickers
                            if ticker in market_data
                            and previous_date in market_data[ticker]
                        }

                        daily_return = self.calculate_daily_return(
                            current_prices, previous_prices, target_allocations
                        )
                        cumulative_return = (1 + previous_cumulative_return) * (
                            1 + daily_return
                        ) - 1
                        previous_cumulative_return = cumulative_return

                    # Update volatility calculation
                    if daily_return != 0.0:
                        daily_returns_history.append(daily_return)

                    volatility = self.calculate_volatility(daily_returns_history)

                    # Create snapshot
                    snapshot_item = self.create_snapshot(
                        request,
                        trading_date,
                        daily_return,
                        cumulative_return,
                        volatility,
                        target_allocations,
                    )
                    snapshots_to_write.append(snapshot_item)

                    logger.info("Prepared snapshot for %s: daily=%s, cumulative=%s", trading_date, daily_return, cumulative_return)

                except Exception as e:
                    logger.exception("Error preparing snapshot for %s: %s", trading_date, e)

            # Batch write snapshots
            snapshots_created = 0
            if snapshots_to_write:
                logger.info("Batch writing %s snapshots", len(snapshots_to_write))

                with self.batch_writer_context(
                    "synthetic-portfolio-snapshots"
                ) as batch:
                    for item in snapshots_to_write:
                        try:
                            batch.put_item(Item=item)
                            snapshots_created += 1
                        except Exception as e:
                            logger.exception("Error in batch write: %s", e)

                logger.info("Successfully wrote %s snapshots", snapshots_created)

                # Update synthetic portfolio with latest snapshot data
                logger.info("PREPARING TO UPDATE PORTFOLIO: %s snapshots available", len(snapshots_to_write))
                latest_snapshot = snapshots_to_write[
                    -1
                ]  # Last snapshot is the most recent
                logger.info("Latest snapshot keys: %s", list(latest_snapshot.keys()))
                logger.info("Latest snapshot daily_return: %s", latest_snapshot.get('daily_return', 'NOT FOUND'))
                logger.info("Latest snapshot cumulative_return: %s", latest_snapshot.get('cumulative_return', 'NOT FOUND'))

                self.update_synthetic_portfolio_with_latest_snapshot(
                    request.synthetic_portfolio_id, latest_snapshot
                )
                logger.info("UPDATE METHOD COMPLETED")
            else:
                logger.warning("NO SNAPSHOTS TO UPDATE PORTFOLIO WITH")

            # Prepare response
            result_data = {
                "synthetic_portfolio_id": request.synthetic_portfolio_id,
                "snapshots_created": snapshots_created,
                "date_range": f"{request.start_date} to {request.latest_date}",
                "target_allocations": target_allocations,
                "number_of_positions": len(request.tickers),
                "processing_timestamp": datetime.now(UTC).isoformat(),
            }

            return self._create_response(
                is_http_request,
                201,
                result_data,
                f"Successfully created {snapshots_created} snapshots",
            )

        except ValidationError as e:
            logger.exception("Validation error: %s", e)
            return self._create_error_response(
                is_http_request, 400, str(e), "Validation failed"
            )
        except Exception as e:
            logger.exception("Snapshot creation error: %s", e)
            return self._create_error_response(
                is_http_request, 500, str(e), "Snapshot creation failed"
            )

    def get_synthetic_portfolios(
        self, body: dict[str, Any], is_http_request: bool = True
    ) -> dict[str, Any]:
        """Retrieve synthetic portfolios for a user."""
        try:
            self.validate_request(body, ["user_id"])

            user_id = body["user_id"]
            portfolio_id = body.get("portfolio_id")
            creation_method = body.get("creation_method")

            logger.info("Retrieving synthetic portfolios for user %s", user_id)

            # Query DynamoDB
            table = self.get_table("synthetic-portfolios")
            response = table.query(
                IndexName="UserSyntheticPortfoliosIndex",
                KeyConditionExpression="user_id = :user_id",
                ExpressionAttributeValues={":user_id": user_id},
            )

            # Filter and format portfolios
            portfolios = []
            for item in response["Items"]:
                portfolio = SyntheticPortfolio.from_dynamodb_item(item)

                # Apply optional filters
                if portfolio_id and portfolio.portfolio_id != portfolio_id:
                    continue
                if creation_method and portfolio.creation_method != creation_method:
                    continue

                portfolios.append(
                    {
                        "synthetic_portfolio_id": portfolio.synthetic_portfolio_id,
                        "portfolio_id": portfolio.portfolio_id,
                        "user_id": portfolio.user_id,
                        "creation_method": portfolio.creation_method,
                        "target_allocations": portfolio.target_allocations,
                        "description": portfolio.description,
                        "strategy_rationale": portfolio.strategy_rationale,
                        "created_date": portfolio.created_date.isoformat(),
                        "number_of_positions": portfolio.number_of_positions,
                        "tickers": portfolio.tickers,
                    }
                )

            result_data = {"portfolios": portfolios, "count": len(portfolios)}
            return self._create_response(
                is_http_request,
                200,
                result_data,
                f"Retrieved {len(portfolios)} synthetic portfolios",
            )

        except ValidationError as e:
            logger.exception("Validation error: %s", e)
            return self._create_error_response(
                is_http_request, 400, str(e), "Validation failed"
            )
        except Exception as e:
            logger.exception("Portfolio retrieval error: %s", e)
            return self._create_error_response(
                is_http_request, 500, str(e), "Portfolio retrieval failed"
            )

    def health_check(self, is_http_request: bool = True) -> dict[str, Any]:
        """Health check endpoint."""
        result_data = {
            "status": "healthy",
            "timestamp": datetime.now(UTC).isoformat(),
            "environment": ENVIRONMENT,
        }
        return self._create_response(
            is_http_request, 200, result_data, "Service is healthy"
        )

    def _create_response(
        self,
        is_http_request: bool,
        status_code: int,
        data: dict[str, Any],
        message: str,
    ) -> dict[str, Any]:
        """Create standardized response."""
        response_data = {"success": True, "data": data, "message": message}

        if is_http_request:
            return self._create_cors_response(status_code, response_data)
        return {"status": "success", "message": message, "data": data}

    def _create_error_response(
        self, is_http_request: bool, status_code: int, error: str, message: str
    ) -> dict[str, Any]:
        """Create standardized error response."""
        response_data = {"success": False, "error": error, "message": message}

        if is_http_request:
            return self._create_cors_response(status_code, response_data)
        msg = f"{message}: {error}"
        raise Exception(msg)

    def update_synthetic_portfolio_with_latest_snapshot(
        self, synthetic_portfolio_id: str, latest_snapshot: dict[str, Any]
    ) -> None:
        """Update synthetic portfolio record with latest snapshot data."""
        try:
            logger.info("🔄 STARTING UPDATE: synthetic portfolio %s", synthetic_portfolio_id)
            logger.info("📊 Latest snapshot data structure: %s", list(latest_snapshot.keys()))

            # Extract latest returns from the final snapshot
            latest_daily_return = float(latest_snapshot.get("daily_return", 0))
            latest_cumulative_return = float(
                latest_snapshot.get("cumulative_return", 0)
            )
            latest_volatility = float(latest_snapshot.get("volatility", 0))
            latest_trading_date = latest_snapshot.get("trading_date")

            logger.info("📈 Extracted values:")
            logger.info("  Daily return: %s (type: %s)", latest_daily_return, type(latest_daily_return))
            logger.info("  Cumulative return: %s (type: %s)", latest_cumulative_return, type(latest_cumulative_return))
            logger.info("  Volatility: %s (type: %s)", latest_volatility, type(latest_volatility))
            logger.info("  Trading date: %s (type: %s)", latest_trading_date, type(latest_trading_date))

            # Update synthetic portfolio record
            synthetic_portfolios_table = self.get_table("synthetic-portfolios")
            logger.info("🗄️ Got synthetic portfolios table: %s", synthetic_portfolios_table.table_name)

            # Convert to Decimal with detailed logging
            dr_decimal = Decimal(str(latest_daily_return))
            cr_decimal = Decimal(str(latest_cumulative_return))
            vol_decimal = Decimal(str(latest_volatility))

            logger.info("💱 Converted to Decimal:")
            logger.info("  Daily return: %s", dr_decimal)
            logger.info("  Cumulative return: %s", cr_decimal)
            logger.info("  Volatility: %s", vol_decimal)

            update_response = synthetic_portfolios_table.update_item(
                Key={"synthetic_portfolio_id": synthetic_portfolio_id},
                UpdateExpression="""
                    SET daily_return = :dr,
                        cumulative_return = :cr,
                        volatility = :vol,
                        last_snapshot_date = :lsd,
                        last_updated = :lu
                """,
                ExpressionAttributeValues={
                    ":dr": dr_decimal,
                    ":cr": cr_decimal,
                    ":vol": vol_decimal,
                    ":lsd": latest_trading_date,
                    ":lu": datetime.now(UTC).isoformat(),
                },
                ReturnValues="ALL_NEW",  # Return the updated item
            )

            logger.info("✅ DynamoDB UPDATE SUCCESSFUL!")
            logger.info("📋 Updated attributes: %s).keys()}", update_response.get('Attributes', {)

            # Verify the update
            updated_item = update_response.get("Attributes", {})
            updated_daily = updated_item.get("daily_return", "Not found")
            updated_cumulative = updated_item.get("cumulative_return", "Not found")

            logger.info("🔍 VERIFICATION - Updated portfolio values:")
            logger.info("  Daily return: %s", updated_daily)
            logger.info("  Cumulative return: %s", updated_cumulative)
            logger.info("  Volatility: %s", updated_item.get('volatility', 'Not found'))
            logger.info("  Last snapshot date: %s", updated_item.get('last_snapshot_date', 'Not found'))
            logger.info("  Last updated: %s", updated_item.get('last_updated', 'Not found'))

        except Exception as e:
            logger.exception("❌ ERROR updating synthetic portfolio %s: %s", synthetic_portfolio_id, e)
            logger.exception("📊 Snapshot data that failed: %s", latest_snapshot)
            import traceback

            logger.exception("🔍 Full traceback: %s", traceback.format_exc())
            # Don't fail the entire operation if portfolio update fails

    def get_synthetic_portfolio_snapshots(
        self,
        body: dict[str, Any],
        is_http_request: bool = True,
        event: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Get synthetic portfolio snapshots for a given portfolio and date range.

        Expected parameters (body or query parameters):
        - user_id: User identifier
        - portfolio_id: Portfolio identifier
        - start_date: Start date (YYYY-MM-DD)
        - end_date: End date (YYYY-MM-DD)
        - limit: Optional limit (default: no limit)
        """
        try:
            # Extract parameters from body first, then fall back to query parameters
            # This is needed because the frontend sends parameters as query params
            user_id = body.get("user_id")
            portfolio_id = body.get("portfolio_id")
            start_date = body.get("start_date")
            end_date = body.get("end_date")
            limit = body.get("limit", 0)  # 0 means no limit

            # If parameters not in body, check query parameters from the event
            if (
                not all([user_id, portfolio_id, start_date, end_date])
                and event
                and is_http_request
            ):
                query_params = event.get("queryStringParameters") or {}
                user_id = user_id or query_params.get("user_id")
                portfolio_id = portfolio_id or query_params.get("portfolio_id")
                start_date = start_date or query_params.get("start_date")
                end_date = end_date or query_params.get("end_date")
                limit = limit or int(query_params.get("limit", 0))

                logger.info("Extracted from query params: user_id=%s, portfolio_id=%s, start_date=%s, end_date=%s", user_id, portfolio_id, start_date, end_date)

            # Validate required parameters
            if not all([user_id, portfolio_id, start_date, end_date]):
                return self._create_error_response(
                    is_http_request,
                    400,
                    "Missing required parameters",
                    "user_id, portfolio_id, start_date, and end_date are required",
                )

            logger.info("🔍 Getting synthetic portfolio snapshots for portfolio %s, user %s", portfolio_id, user_id)
            logger.info("📅 Date range: %s to %s", start_date, end_date)

            # Get synthetic portfolio snapshots table
            snapshots_table = self.get_table("synthetic-portfolio-snapshots")

            # Query snapshots using the PortfolioSnapshotsIndex GSI
            # This GSI has portfolio_id as hash key and trading_date as range key
            query_kwargs = {
                "IndexName": "PortfolioSnapshotsIndex",
                "KeyConditionExpression": Key("portfolio_id").eq(portfolio_id)
                & Key("trading_date").between(start_date, end_date),
                "ScanIndexForward": True,  # Sort by trading_date ascending
            }

            # Use paginated query to get all snapshots
            snapshots = paginated_query(snapshots_table, query_kwargs, limit)

            logger.info("📊 Found %s synthetic portfolio snapshots", len(snapshots))

            # Convert Decimal types to float for JSON serialization
            processed_snapshots = []
            for snapshot in snapshots:
                processed_snapshot = self._convert_decimals_to_floats(snapshot)
                processed_snapshots.append(processed_snapshot)

            return self._create_response(
                is_http_request,
                200,
                {
                    "all_snapshots": processed_snapshots,
                    "count": len(processed_snapshots),
                    "date_range": {"start_date": start_date, "end_date": end_date},
                },
                f"Retrieved {len(processed_snapshots)} synthetic portfolio snapshots",
            )

        except Exception as e:
            logger.exception("❌ Error getting synthetic portfolio snapshots: %s", e)
            import traceback

            logger.exception("🔍 Full traceback: %s", traceback.format_exc())
            return self._create_error_response(
                is_http_request,
                500,
                str(e),
                "Failed to retrieve synthetic portfolio snapshots",
            )

    def _convert_decimals_to_floats(self, obj):
        """Convert Decimal types to float for JSON serialization."""
        if isinstance(obj, dict):
            return {k: self._convert_decimals_to_floats(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._convert_decimals_to_floats(v) for v in obj]
        if isinstance(obj, Decimal):
            return float(obj)
        return obj

    def _create_cors_response(self, status_code: int, body: Any) -> dict[str, Any]:
        """Create CORS-enabled response."""
        return {
            "statusCode": status_code,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type, Authorization, X-Requested-With",
            },
            "body": json.dumps(body, default=str),
        }


# Global handler instance
handler = SyntheticPortfolioHandler()


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Main Lambda handler entry point."""
    try:
        logger.info("Processing request: %s %s", event.get('httpMethod', 'DIRECT'), event.get('path', 'N/A'))

        # Handle CORS preflight
        if event.get("httpMethod") == "OPTIONS":
            return handler._create_cors_response(200, {"message": "CORS preflight"})

        # Parse request
        body, action, is_http_request = parse_lambda_event(event)

        if not action:
            logger.error("Missing action field. Event keys: %s", list(event.keys()))
            msg = "Missing required field: action"
            raise ValidationError(msg)

        # Route to appropriate handler method
        # For get_synthetic_portfolio_snapshots, pass the original event to access query params
        if action == "get_synthetic_portfolio_snapshots":
            return handler.get_synthetic_portfolio_snapshots(
                body, is_http_request, event
            )

        route_map = {
            "create_daily_snapshots": handler.create_daily_snapshots,
            "get_synthetic_portfolios": handler.get_synthetic_portfolios,
            "health_check": lambda body, is_http: handler.health_check(is_http),
        }

        if action not in route_map:
            msg = f"Unsupported action: {action}"
            raise ValueError(msg)

        return route_map[action](body, is_http_request)

    except Exception as e:
        logger.exception("Lambda handler error: %s", e)
        if "httpMethod" in event:
            return handler._create_cors_response(
                500,
                {"success": False, "error": str(e), "message": "Internal server error"},
            )
        raise


def parse_lambda_event(event: dict[str, Any]) -> tuple[dict[str, Any], str, bool]:
    """Parse Lambda event to extract body, action, and request type."""
    is_http_request = "httpMethod" in event

    if is_http_request:
        # API Gateway request
        body_str = event.get("body", "{}")
        try:
            body = json.loads(body_str) if body_str else {}
        except json.JSONDecodeError:
            body = {}

        # Extract action from body or query parameters
        action = body.get("action") or event.get("queryStringParameters", {}).get(
            "action"
        )
    else:
        # Direct Lambda invocation
        body = event
        action = body.get("action")

    return body, action, is_http_request
