"""
Lightweight Market Data service for AWS Lambda functions.

Optimized for Lambda environment with DynamoDB caching and yfinance integration.
"""

import json
import random
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import boto3
from botocore.exceptions import ClientError

# No direct yfinance import - use Lambda service instead
YFINANCE_AVAILABLE = False  # Always False since we use Lambda service


class LambdaMarketDataService:
    """
    Lightweight market data service for Lambda functions.

    Provides market data access with DynamoDB caching and yfinance fallback.
    """

    def __init__(self, market_data_table_name: str, logger=None) -> None:
        """
        Initialize the market data service.

        Args:
            market_data_table_name: DynamoDB table name for market data
            logger: Optional logger instance
        """
        self.dynamodb = boto3.resource("dynamodb")
        self.market_data_table = self.dynamodb.Table(market_data_table_name)
        self.coverage_table = self.dynamodb.Table(
            "llm-investing-coach-dev-market-data-coverage"
        )
        self.logger = logger
        self.lambda_client = boto3.client("lambda")
        self.yfinance_function_name = "llm-investing-coach-dev-yfinance-service"

        if self.logger:
            self.logger.info(
                "Market data methods available: Lambda yfinance service, DynamoDB cache"
            )

    def _log(self, level: str, message: str, **kwargs) -> None:
        """Internal logging method."""
        if self.logger:
            getattr(self.logger, level)(message, **kwargs)
        else:
            pass

    def fetch_price_with_retry(self, ticker: str, max_retries: int = 3) -> float:
        """Fetch price using Lambda yfinance service."""

        try:
            # Call yfinance Lambda service
            payload = {"action": "get_current_price", "ticker": ticker}

            response = self.lambda_client.invoke(
                FunctionName=self.yfinance_function_name, Payload=json.dumps(payload)
            )

            result = json.loads(response["Payload"].read())
            self._log("debug", f"Lambda response for {ticker}: {result}")

            if result.get("statusCode") == 200:
                # Check if body is already parsed or needs parsing
                body = result.get("body")
                if isinstance(body, str):
                    body = json.loads(body)
                price = body.get("price")
                if price and price > 0:
                    self._log("info", f"Got price for {ticker} via Lambda: ${price}")
                    return float(price)
                self._log(
                    "warning", f"Lambda returned invalid price for {ticker}: {price}"
                )
            else:
                self._log(
                    "warning",
                    f"Lambda service returned status {result.get('statusCode')} for {ticker}",
                )

            return 0.0

        except Exception as e:
            self._log("error", f"Lambda service call failed for {ticker}: {e}")
            return 0.0

    def fetch_historical_data_lambda(
        self, ticker: str, start_date: str, end_date: str
    ) -> dict[str, Any]:
        """
        Fetch historical data using intelligent caching with Lambda yfinance service.

        This method:
        1. Checks if data exists in DynamoDB coverage table
        2. Returns cached data if available
        3. Calls Lambda service for new data if needed
        4. Updates coverage and stores new data
        """

        try:
            # Step 1: Check data coverage
            coverage_info = self.check_data_coverage(ticker, start_date, end_date)

            if coverage_info["has_coverage"]:
                self._log(
                    "info",
                    f"Using cached data for {ticker} from {start_date} to {end_date}",
                )
                return coverage_info["existing_data"]

            # Step 2: Need to fetch from Lambda service
            self._log(
                "info",
                f"Fetching new data for {ticker} from {start_date} to {end_date} via Lambda",
            )

            payload = {
                "action": "get_historical_data",
                "ticker": ticker,
                "start_date": start_date,
                "end_date": end_date,
            }

            response = self.lambda_client.invoke(
                FunctionName=self.yfinance_function_name, Payload=json.dumps(payload)
            )

            result = json.loads(response["Payload"].read())

            if result.get("statusCode") == 200:
                # Check if body is already parsed or needs parsing
                body = result.get("body")
                if isinstance(body, str):
                    body = json.loads(body)
                data = body.get("data", {})

                if data:
                    # Step 3: Store new data to DynamoDB
                    self.store_historical_data_to_dynamodb(ticker, data)

                    # Step 4: Update coverage tracking
                    self.update_data_coverage(ticker, start_date, end_date)

                    self._log(
                        "info",
                        f"Successfully ingested and cached {len(data)} historical data points for {ticker}",
                    )
                else:
                    self._log(
                        "warning", f"Lambda service returned empty data for {ticker}"
                    )

                return data

            self._log(
                "warning",
                f"Lambda service returned status {result.get('statusCode')} for {ticker}",
            )
            return {}

        except Exception as e:
            self._log("error", f"Lambda historical data call failed for {ticker}: {e}")
            return {}

    def check_data_coverage(
        self, ticker: str, start_date: str, end_date: str
    ) -> dict[str, Any]:
        """
        Check if historical data for the given ticker and date range exists in DynamoDB.

        Args:
            ticker: Stock ticker symbol
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format

        Returns:
            Dict with coverage info: {
                'has_coverage': bool,
                'existing_data': dict or None,
                'coverage_start': str or None,
                'coverage_end': str or None
            }
        """
        try:
            self._log(
                "debug",
                f"Checking coverage for {ticker} from {start_date} to {end_date}",
            )

            # Test table access first
            try:
                table_status = self.coverage_table.table_status
                self._log("debug", f"Coverage table accessible, status: {table_status}")
            except Exception as table_error:
                self._log("error", f"Cannot access coverage table: {table_error}")
                return {
                    "has_coverage": False,
                    "existing_data": None,
                    "coverage_start": None,
                    "coverage_end": None,
                }

            # Get coverage record for ticker
            response = self.coverage_table.get_item(Key={"ticker": ticker})
            self._log("debug", f"Coverage check response: {response}")

            if "Item" not in response:
                self._log("debug", f"No coverage record found for {ticker}")
                return {
                    "has_coverage": False,
                    "existing_data": None,
                    "coverage_start": None,
                    "coverage_end": None,
                }

            coverage_item = response["Item"]
            coverage_start = coverage_item.get("start_date")
            coverage_end = coverage_item.get("end_date")

            # Check if requested range is within existing coverage
            if coverage_start and coverage_end:
                if start_date >= coverage_start and end_date <= coverage_end:
                    # Full coverage exists, fetch data from market data table
                    self._log(
                        "info",
                        f"Full coverage exists for {ticker} from {coverage_start} to {coverage_end}",
                    )

                    # Fetch historical data from market data table
                    existing_data = self._fetch_historical_from_dynamodb(
                        ticker, start_date, end_date
                    )

                    return {
                        "has_coverage": True,
                        "existing_data": existing_data,
                        "coverage_start": coverage_start,
                        "coverage_end": coverage_end,
                    }

            self._log(
                "debug",
                f"Partial or no coverage for {ticker}. Existing: {coverage_start} to {coverage_end}, Requested: {start_date} to {end_date}",
            )
            return {
                "has_coverage": False,
                "existing_data": None,
                "coverage_start": coverage_start,
                "coverage_end": coverage_end,
            }

        except Exception as e:
            self._log("error", f"Error checking data coverage for {ticker}: {e}")
            return {
                "has_coverage": False,
                "existing_data": None,
                "coverage_start": None,
                "coverage_end": None,
            }

    def _fetch_historical_from_dynamodb(
        self, ticker: str, start_date: str, end_date: str
    ) -> dict[str, Any]:
        """
        Fetch historical data from DynamoDB market data table using efficient query.

        Args:
            ticker: Stock ticker symbol
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format

        Returns:
            Dictionary of historical data by date
        """
        try:
            from boto3.dynamodb.conditions import Key

            historical_data = {}

            # Use DynamoDB query for efficient range retrieval
            # This makes ONE call instead of multiple get_item calls
            self._log(
                "debug",
                f"Querying DynamoDB for {ticker} from {start_date} to {end_date}",
            )

            response = self.market_data_table.query(
                KeyConditionExpression=Key("ticker").eq(ticker)
                & Key("trading_date").between(start_date, end_date),
                FilterExpression=Key("data_type").eq(
                    "historical"
                ),  # Only get historical data
                ProjectionExpression="trading_date, open_price, high_price, low_price, close_price, volume",  # Only fetch needed attributes
            )

            items = response.get("Items", [])
            self._log("debug", f"DynamoDB query returned {len(items)} items")

            # Process the results efficiently using dictionary comprehension
            historical_data.update(
                {
                    item["trading_date"]: {
                        "open": float(item.get("open_price", 0)),
                        "high": float(item.get("high_price", 0)),
                        "low": float(item.get("low_price", 0)),
                        "close": float(item.get("close_price", 0)),
                        "volume": int(item.get("volume", 0)),
                    }
                    for item in items
                    if item.get("trading_date")
                }
            )

            # Handle pagination if there are more results
            while "LastEvaluatedKey" in response:
                self._log("debug", "Fetching additional page of results")
                response = self.market_data_table.query(
                    KeyConditionExpression=Key("ticker").eq(ticker)
                    & Key("trading_date").between(start_date, end_date),
                    FilterExpression=Key("data_type").eq("historical"),
                    ProjectionExpression="trading_date, open_price, high_price, low_price, close_price, volume",  # Only fetch needed attributes
                    ExclusiveStartKey=response["LastEvaluatedKey"],
                )

                items = response.get("Items", [])
                # Process pagination results efficiently
                historical_data.update(
                    {
                        item["trading_date"]: {
                            "open": float(item.get("open_price", 0)),
                            "high": float(item.get("high_price", 0)),
                            "low": float(item.get("low_price", 0)),
                            "close": float(item.get("close_price", 0)),
                            "volume": int(item.get("volume", 0)),
                        }
                        for item in items
                        if item.get("trading_date")
                    }
                )

            self._log(
                "info",
                f"Efficiently retrieved {len(historical_data)} historical records for {ticker} from DynamoDB using query",
            )
            return historical_data

        except Exception as e:
            self._log(
                "error",
                f"Error fetching historical data from DynamoDB for {ticker}: {e}",
            )
            return {}

    def update_data_coverage(
        self, ticker: str, new_start_date: str, new_end_date: str
    ) -> None:
        """
        Update the coverage record for a ticker after new data ingestion.

        Args:
            ticker: Stock ticker symbol
            new_start_date: New start date from ingestion
            new_end_date: New end date from ingestion
        """
        try:
            from datetime import UTC, datetime

            self._log(
                "info",
                f"Attempting to update coverage for {ticker} with range {new_start_date} to {new_end_date}",
            )

            # Test table access first
            try:
                table_description = self.coverage_table.table_status
                self._log("debug", f"Coverage table status: {table_description}")
            except Exception as table_error:
                self._log("error", f"Cannot access coverage table: {table_error}")
                return

            # Get existing coverage
            response = self.coverage_table.get_item(Key={"ticker": ticker})
            self._log("debug", f"Coverage table get_item response: {response}")

            if "Item" in response:
                # Update existing record
                existing_item = response["Item"]
                existing_start = existing_item.get("start_date")
                existing_end = existing_item.get("end_date")

                # Determine new coverage range (extend or prepend)
                final_start = (
                    min(new_start_date, existing_start)
                    if existing_start
                    else new_start_date
                )
                final_end = (
                    max(new_end_date, existing_end) if existing_end else new_end_date
                )

                self._log(
                    "info",
                    f"Updating coverage for {ticker}: {existing_start}-{existing_end} -> {final_start}-{final_end}",
                )
            else:
                # Create new record
                final_start = new_start_date
                final_end = new_end_date
                self._log(
                    "info",
                    f"Creating new coverage record for {ticker}: {final_start}-{final_end}",
                )

            # Update coverage table
            item_to_put = {
                "ticker": ticker,
                "start_date": final_start,
                "end_date": final_end,
                "last_updated": datetime.now(UTC).isoformat(),
                "total_days": (
                    datetime.strptime(final_end, "%Y-%m-%d").replace(tzinfo=UTC)
                    - datetime.strptime(final_start, "%Y-%m-%d").replace(tzinfo=UTC)
                ).days
                + 1,
            }

            self._log("debug", f"Putting item to coverage table: {item_to_put}")

            put_response = self.coverage_table.put_item(Item=item_to_put)
            self._log("debug", f"Coverage table put_item response: {put_response}")

            self._log("info", f"Successfully updated coverage for {ticker}")

        except Exception as e:
            self._log("error", f"Error updating data coverage for {ticker}: {e}")
            import traceback

            self._log("error", f"Coverage update traceback: {traceback.format_exc()}")

    def store_historical_data_to_dynamodb(
        self, ticker: str, historical_data: dict[str, Any]
    ) -> None:
        """
        Store historical data to DynamoDB market data table.

        Args:
            ticker: Stock ticker symbol
            historical_data: Dictionary of historical data by date
        """
        try:
            from datetime import UTC, datetime
            from decimal import Decimal

            stored_count = 0

            for date_str, data in historical_data.items():
                try:
                    # Convert float values to Decimal for DynamoDB
                    item = {
                        "ticker": ticker,
                        "trading_date": date_str,
                        "data_type": "historical",
                        "open_price": Decimal(str(data.get("open", 0))),
                        "high_price": Decimal(str(data.get("high", 0))),
                        "low_price": Decimal(str(data.get("low", 0))),
                        "close_price": Decimal(str(data.get("close", 0))),
                        "current_price": Decimal(
                            str(data.get("close", 0))
                        ),  # Use close as current
                        "volume": int(data.get("volume", 0)),
                        "created_at": datetime.now(UTC).isoformat(),
                        "updated_at": datetime.now(UTC).isoformat(),
                        "ingestion_method": "lambda_yfinance_service",
                    }

                    self.market_data_table.put_item(Item=item)
                    stored_count += 1

                except Exception as e:
                    self._log(
                        "error", f"Error storing data for {ticker} on {date_str}: {e}"
                    )

            self._log(
                "info",
                f"Stored {stored_count} historical records for {ticker} to DynamoDB",
            )

        except Exception as e:
            self._log("error", f"Error storing historical data for {ticker}: {e}")

    def fetch_multiple_prices_lambda(self, tickers: list[str]) -> dict[str, float]:
        """Fetch multiple prices using Lambda yfinance service."""

        try:
            payload = {"action": "get_multiple_prices", "tickers": tickers}

            response = self.lambda_client.invoke(
                FunctionName=self.yfinance_function_name, Payload=json.dumps(payload)
            )

            result = json.loads(response["Payload"].read())
            self._log("debug", f"Lambda multiple prices response: {result}")

            if result.get("statusCode") == 200:
                # Check if body is already parsed or needs parsing
                body = result.get("body")
                if isinstance(body, str):
                    body = json.loads(body)
                prices = body.get("prices", {})
                self._log(
                    "info",
                    f"Got {len(prices)} prices for {len(tickers)} tickers via Lambda",
                )
                return prices
            self._log(
                "warning",
                f"Lambda service returned status {result.get('statusCode')} for multiple prices",
            )

            return {}

        except Exception as e:
            self._log("error", f"Lambda multiple prices call failed: {e}")
            return {}

    def get_current_price(self, ticker: str) -> float | None:
        """
        Get current price for a ticker with DynamoDB cache and yfinance fallback.

        Args:
            ticker: Stock ticker symbol

        Returns:
            Current price or None if unavailable
        """
        try:
            # Try to get from DynamoDB cache first
            current_date = datetime.now(UTC).strftime("%Y-%m-%d")
            response = self.market_data_table.get_item(
                Key={"ticker": ticker, "trading_date": current_date}
            )

            if "Item" in response:
                item = response["Item"]
                price = float(item.get("close_price", item.get("current_price", 0)))
                if price > 0:
                    self._log("info", f"Found cached price for {ticker}: ${price}")
                    return price

            # If not in cache and yfinance is available, fetch from yfinance
            if YFINANCE_AVAILABLE:
                self._log("info", f"Cache miss for {ticker}, fetching from yfinance")
                price = self.fetch_price_with_retry(ticker)

                if price > 0:
                    # Cache the fetched price
                    try:
                        self.cache_current_price(ticker, price, current_date)
                    except Exception as cache_error:
                        self._log(
                            "warning",
                            f"Failed to cache price for {ticker}: {cache_error}",
                        )

                    return price

            return None

        except ClientError as e:
            self._log("error", f"Error getting current price for {ticker}: {e}")
            return None

    def cache_current_price(self, ticker: str, price: float, date: str) -> None:
        """Cache current price in DynamoDB."""
        try:
            item = {
                "ticker": ticker,
                "trading_date": date,
                "data_type": "current_price",
                "close_price": Decimal(str(price)),
                "current_price": Decimal(str(price)),
                "created_at": datetime.now(UTC).isoformat(),
                "updated_at": datetime.now(UTC).isoformat(),
                "ingestion_method": "auto_yfinance",
                "ttl": int((datetime.now(UTC) + timedelta(days=7)).timestamp()),
            }

            self.market_data_table.put_item(Item=item)
            self._log("info", f"Cached current price for {ticker}: ${price}")

        except Exception as e:
            self._log("error", f"Failed to cache price for {ticker}: {e}")

    def fetch_historical_data_with_retry(
        self, ticker: str, start_date: str, end_date: str, max_retries: int = 3
    ):
        hist_df = None

        for attempt in range(max_retries):
            try:
                if attempt > 0:
                    time.sleep(random.uniform(2, 4))

                stock = yf.Ticker(ticker)

                # Try different time periods and parameters
                approaches = [
                    {"start": start_date, "end": end_date, "auto_adjust": True},
                    {"period": "1mo", "auto_adjust": True},
                    {"period": "3mo", "auto_adjust": True},
                    {"period": "1y", "auto_adjust": True},
                ]

                for approach in approaches:
                    try:
                        logger.info("Trying approach: %s", approach)

                        if "period" in approach:
                            hist_df = stock.history(
                                period=approach["period"],
                                auto_adjust=approach["auto_adjust"],
                            )
                        else:
                            hist_df = stock.history(
                                start=approach["start"],
                                end=approach["end"],
                                auto_adjust=approach["auto_adjust"],
                            )

                        if not hist_df.empty:
                            logger.info("Got %s records for %s", len(hist_df), ticker)
                            break

                    except Exception as approach_error:
                        logger.debug("Approach failed: %s", str(approach_error))
                        continue

                if not hist_df.empty:
                    break

            except Exception as attempt_error:
                logger.warning(
                    "Attempt %s failed for %s: %s",
                    attempt + 1,
                    ticker,
                    str(attempt_error),
                )

        # Process results
        if hist_df is None or hist_df.empty:
            logger.warning("No historical data retrieved for %s", ticker)
            return None

        # Convert to our format
        hist_df.index = hist_df.index.date
        hist_df.index = hist_df.index.astype(str)
        hist_df.columns = [col.lower().replace(" ", "_") for col in hist_df.columns]

        historical_data = hist_df.to_dict(orient="index")

        # Filter to requested date range if needed
        if start_date and end_date:
            filtered_data = {}
            for date_str, data in historical_data.items():
                if start_date <= date_str <= end_date:
                    filtered_data[date_str] = data
            historical_data = filtered_data

        logger.info(
            "Successfully processed %s records for %s", len(historical_data), ticker
        )

        return historical_data

    def get_multiple_current_prices(self, tickers: list[str]) -> dict[str, float]:
        """
        Get current prices for multiple tickers.

        Args:
            tickers: List of ticker symbols

        Returns:
            Dictionary of ticker -> price mappings
        """
        prices = {}
        current_date = datetime.now(UTC).strftime("%Y-%m-%d")

        try:
            # Batch get from DynamoDB
            keys = [{"ticker": ticker, "date": current_date} for ticker in tickers]

            response = self.dynamodb.batch_get_item(
                RequestItems={self.market_data_table.name: {"Keys": keys}}
            )

            for item in response.get("Responses", {}).get(
                self.market_data_table.name, []
            ):
                prices[item["ticker"]] = float(item["current_price"])

            return prices

        except ClientError:
            return {}

    def cache_market_data(
        self, ticker: str, date: str, price_data: dict[str, Any]
    ) -> bool:
        """
        Cache market data in DynamoDB.

        Args:
            ticker: Stock ticker symbol
            date: Date (YYYY-MM-DD)
            price_data: Price data to cache

        Returns:
            True if successful, False otherwise
        """
        try:
            item = {
                "ticker": ticker,
                "date": date,
                "current_price": float(price_data.get("current_price", 0.0)),
                "open_price": float(price_data.get("open_price", 0.0)),
                "high_price": float(price_data.get("high_price", 0.0)),
                "low_price": float(price_data.get("low_price", 0.0)),
                "volume": int(price_data.get("volume", 0)),
                "timestamp": datetime.now(UTC).isoformat(),
            }

            self.market_data_table.put_item(Item=item)
            return True

        except ClientError:
            return False

    def validate_ticker(self, ticker: str) -> bool:
        """
        Validate ticker format.

        Args:
            ticker: Stock ticker symbol

        Returns:
            True if valid, False otherwise
        """
        if not ticker or not isinstance(ticker, str):
            return False

        # Basic validation - alphanumeric and common symbols
        return ticker.replace(".", "").replace("-", "").isalnum() and len(ticker) <= 10

    def format_price_response(
        self, ticker: str, price: float | None, timestamp: datetime | None = None
    ) -> dict[str, Any]:
        """
        Format price response for Lambda return.

        Args:
            ticker: Stock ticker symbol
            price: Price value
            timestamp: Price timestamp

        Returns:
            Formatted response dictionary
        """
        return {
            "ticker": ticker,
            "price": price,
            "timestamp": (timestamp or datetime.now(UTC)).isoformat(),
            "available": price is not None,
        }

    def get_portfolio_market_data_sync(
        self, tickers: list[str], date: str | None = None
    ) -> dict[str, dict[str, Any]]:
        """
        Get market data for all tickers in a portfolio (synchronous version).

        Args:
            tickers: List of ticker symbols
            date: Date for historical data (YYYY-MM-DD), None for current

        Returns:
            Dictionary of ticker -> market data mappings
        """
        market_data = {}

        # Use Lambda service for multiple prices (more efficient)
        try:
            prices = self.fetch_multiple_prices_lambda(tickers)
            for ticker in tickers:
                price = prices.get(ticker)
                market_data[ticker] = self.format_price_response(ticker, price)
        except Exception as e:
            self._log("error", f"Error getting market data via Lambda: {e}")
            # Fallback to individual calls
            for ticker in tickers:
                try:
                    price = self.fetch_price_with_retry(ticker, max_retries=1)
                    market_data[ticker] = self.format_price_response(
                        ticker, price if price > 0 else None
                    )
                except Exception as e:
                    self._log("error", f"Error getting market data for {ticker}: {e}")
                    market_data[ticker] = self.format_price_response(ticker, None)

        return market_data

    def validate_market_data_availability_sync(
        self, tickers: list[str]
    ) -> dict[str, bool]:
        """
        Validate market data availability for tickers (synchronous version).

        Args:
            tickers: List of ticker symbols

        Returns:
            Dictionary of ticker -> availability mappings
        """
        availability = {}

        for ticker in tickers:
            try:
                price = self.fetch_price_with_retry(ticker, max_retries=1)
                availability[ticker] = price > 0
            except Exception:
                availability[ticker] = False

        return availability
