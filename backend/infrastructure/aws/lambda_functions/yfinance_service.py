"""
Dedicated yfinance Lambda function using the working yfinance layer.

This function handles all yfinance operations and is called by other services
to avoid numpy/pandas compatibility issues in their layers.
"""

import json
from datetime import UTC, datetime
from typing import Any

try:
    import yfinance as yf

    YFINANCE_AVAILABLE = True
except ImportError:
    YFINANCE_AVAILABLE = False
    yf = None


def create_response(status_code: int, body: Any) -> dict[str, Any]:
    """Create standardized Lambda response."""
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


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """
    Lambda handler for yfinance operations.

    Supported actions:
    - health_check: Check yfinance availability
    - get_current_price: Get current price for a ticker
    - get_historical_data: Get historical data for a ticker
    - get_ticker_info: Get ticker info/metadata
    - get_multiple_prices: Get current prices for multiple tickers
    """

    try:
        action = event.get("action")
        if not action:
            msg = "Missing required parameter: action"
            raise ValueError(msg)

        # Route to handlers
        if action == "health_check":
            return handle_health_check()
        if action == "get_current_price":
            return handle_get_current_price(event)
        if action == "get_historical_data":
            return handle_get_historical_data(event)
        if action == "get_ticker_info":
            return handle_get_ticker_info(event)
        if action == "get_multiple_prices":
            return handle_get_multiple_prices(event)
        msg = f"Unknown action: {action}"
        raise ValueError(msg)

    except ValueError as e:
        return create_response(
            400,
            {
                "error": f"Validation error: {e!s}",
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )
    except Exception as e:
        return create_response(
            500,
            {
                "error": f"Internal server error: {e!s}",
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )


def handle_health_check() -> dict[str, Any]:
    """Handle health check request."""

    try:
        if not YFINANCE_AVAILABLE:
            return create_response(
                503,
                {
                    "action": "health_check",
                    "status": "unhealthy",
                    "yfinance_available": False,
                    "error": "yfinance not available",
                    "timestamp": datetime.now(UTC).isoformat(),
                },
            )

        # Test yfinance with a quick call
        try:
            ticker = yf.Ticker("AAPL")
            info = ticker.fast_info
            test_price = getattr(info, "last_price", None)

            return create_response(
                200,
                {
                    "action": "health_check",
                    "status": "healthy",
                    "yfinance_available": True,
                    "test_successful": test_price is not None,
                    "test_price": float(test_price) if test_price else None,
                    "timestamp": datetime.now(UTC).isoformat(),
                },
            )

        except Exception as e:
            return create_response(
                503,
                {
                    "action": "health_check",
                    "status": "degraded",
                    "yfinance_available": True,
                    "test_successful": False,
                    "error": str(e),
                    "timestamp": datetime.now(UTC).isoformat(),
                },
            )

    except Exception as e:
        return create_response(
            500,
            {
                "action": "health_check",
                "status": "error",
                "error": str(e),
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )


def handle_get_current_price(event: dict[str, Any]) -> dict[str, Any]:
    """Handle get current price request."""

    try:
        ticker = event.get("ticker")
        if not ticker:
            msg = "Missing required parameter: ticker"
            raise ValueError(msg)

        if not YFINANCE_AVAILABLE:
            msg = "yfinance not available"
            raise RuntimeError(msg)

        # Try multiple methods to get current price
        stock = yf.Ticker(ticker)
        price = None
        method_used = None

        # Method 1: fast_info
        try:
            info = stock.fast_info
            if hasattr(info, "last_price") and info.last_price:
                price = float(info.last_price)
                method_used = "fast_info"
        except Exception:
            pass

        # Method 2: info (slower but more reliable)
        if not price:
            try:
                info = stock.info
                if info.get("regularMarketPrice"):
                    price = float(info["regularMarketPrice"])
                    method_used = "info"
                elif info.get("currentPrice"):
                    price = float(info["currentPrice"])
                    method_used = "info"
            except Exception:
                pass

        # Method 3: recent history
        if not price:
            try:
                hist = stock.history(period="1d")
                if not hist.empty and "Close" in hist.columns:
                    price = float(hist["Close"].iloc[-1])
                    method_used = "history"
            except Exception:
                pass

        if price and price > 0:
            return create_response(
                200,
                {
                    "action": "get_current_price",
                    "ticker": ticker,
                    "price": price,
                    "method_used": method_used,
                    "timestamp": datetime.now(UTC).isoformat(),
                },
            )
        return create_response(
            404,
            {
                "action": "get_current_price",
                "ticker": ticker,
                "price": None,
                "error": "No price data found",
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )

    except Exception as e:
        return create_response(
            500,
            {
                "action": "get_current_price",
                "ticker": event.get("ticker"),
                "error": str(e),
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )


def handle_get_historical_data(event: dict[str, Any]) -> dict[str, Any]:
    """Handle get historical data request."""

    try:
        ticker = event.get("ticker")
        start_date = event.get("start_date")
        end_date = event.get("end_date")
        period = event.get("period", "1mo")  # Default to 1 month

        if not ticker:
            msg = "Missing required parameter: ticker"
            raise ValueError(msg)

        if not YFINANCE_AVAILABLE:
            msg = "yfinance not available"
            raise RuntimeError(msg)

        stock = yf.Ticker(ticker)

        # Use period or date range
        if start_date and end_date:
            hist = stock.history(start=start_date, end=end_date, auto_adjust=True)
        else:
            hist = stock.history(period=period)

        if hist.empty:
            return create_response(
                404,
                {
                    "action": "get_historical_data",
                    "ticker": ticker,
                    "data": {},
                    "count": 0,
                    "error": "No historical data found",
                    "timestamp": datetime.now(UTC).isoformat(),
                },
            )

        # Convert to our format
        hist.index = hist.index.date
        hist.index = hist.index.astype(str)
        hist.columns = [col.lower().replace(" ", "_") for col in hist.columns]
        historical_data = hist.to_dict(orient="index")

        return create_response(
            200,
            {
                "action": "get_historical_data",
                "ticker": ticker,
                "start_date": start_date,
                "end_date": end_date,
                "period": period,
                "data": historical_data,
                "count": len(historical_data),
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )

    except Exception as e:
        return create_response(
            500,
            {
                "action": "get_historical_data",
                "ticker": event.get("ticker"),
                "error": str(e),
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )


def handle_get_ticker_info(event: dict[str, Any]) -> dict[str, Any]:
    """Handle get ticker info request."""

    try:
        ticker = event.get("ticker")
        if not ticker:
            msg = "Missing required parameter: ticker"
            raise ValueError(msg)

        if not YFINANCE_AVAILABLE:
            msg = "yfinance not available"
            raise RuntimeError(msg)

        stock = yf.Ticker(ticker)
        info = stock.info

        # Extract key information
        ticker_info = {
            "symbol": info.get("symbol"),
            "shortName": info.get("shortName"),
            "longName": info.get("longName"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "marketCap": info.get("marketCap"),
            "currency": info.get("currency"),
            "exchange": info.get("exchange"),
            "regularMarketPrice": info.get("regularMarketPrice"),
            "previousClose": info.get("previousClose"),
            "dayLow": info.get("dayLow"),
            "dayHigh": info.get("dayHigh"),
            "fiftyTwoWeekLow": info.get("fiftyTwoWeekLow"),
            "fiftyTwoWeekHigh": info.get("fiftyTwoWeekHigh"),
            "volume": info.get("volume"),
            "averageVolume": info.get("averageVolume"),
        }

        return create_response(
            200,
            {
                "action": "get_ticker_info",
                "ticker": ticker,
                "info": ticker_info,
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )

    except Exception as e:
        return create_response(
            500,
            {
                "action": "get_ticker_info",
                "ticker": event.get("ticker"),
                "error": str(e),
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )


def handle_get_multiple_prices(event: dict[str, Any]) -> dict[str, Any]:
    """Handle get multiple prices request."""

    try:
        tickers = event.get("tickers", [])
        if not tickers:
            msg = "Missing required parameter: tickers"
            raise ValueError(msg)

        if not YFINANCE_AVAILABLE:
            msg = "yfinance not available"
            raise RuntimeError(msg)

        prices = {}
        failed_tickers = []

        for ticker in tickers:
            try:
                stock = yf.Ticker(ticker)
                price = None

                # Try fast_info first
                try:
                    info = stock.fast_info
                    if hasattr(info, "last_price") and info.last_price:
                        price = float(info.last_price)
                except:
                    pass

                # Fallback to history
                if not price:
                    try:
                        hist = stock.history(period="1d")
                        if not hist.empty:
                            price = float(hist["Close"].iloc[-1])
                    except:
                        pass

                if price and price > 0:
                    prices[ticker] = price
                else:
                    failed_tickers.append(ticker)

            except Exception:
                failed_tickers.append(ticker)

        return create_response(
            200,
            {
                "action": "get_multiple_prices",
                "tickers": tickers,
                "prices": prices,
                "failed_tickers": failed_tickers,
                "success_count": len(prices),
                "total_count": len(tickers),
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )

    except Exception as e:
        return create_response(
            500,
            {
                "action": "get_multiple_prices",
                "error": str(e),
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )
