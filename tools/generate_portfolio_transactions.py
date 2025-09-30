#!/usr/bin/env python3
"""
Generate realistic demo transactions using real market data from Lambda service.
"""

import argparse
import json
import logging
import random
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import boto3

# Constants
HTTP_OK = 200
MIN_CASH_BALANCE = 1000
LAMBDA_FUNCTION_NAME = "llm-investing-coach-dev-market-data-service"

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def fetch_market_data_bulk(tickers: list[str], start_date: str, end_date: str) -> dict:
    """Fetch market data for all tickers in the date range using Lambda."""
    logger.info("Fetching market data for all tickers...")

    lambda_client = boto3.client("lambda")
    market_data_cache = {}

    for ticker in tickers:
        logger.info("Fetching market data for %s...", ticker)

        payload = {
            "action": "get_historical_data",
            "ticker": ticker,
            "start_date": start_date,
            "end_date": end_date,
        }

        try:
            response = lambda_client.invoke(
                FunctionName=LAMBDA_FUNCTION_NAME,
                InvocationType="RequestResponse",
                Payload=json.dumps(payload),
            )

            result = json.loads(response["Payload"].read())

            if result.get("statusCode") == HTTP_OK and result.get("body"):
                response_data = json.loads(result["body"])["data"]
                market_data_cache[ticker] = response_data
                logger.info(
                    "✓ Loaded %d data points for %s", len(response_data), ticker
                )
            else:
                logger.warning("✗ No market data found for %s", ticker)
                market_data_cache[ticker] = {}

        except (json.JSONDecodeError, KeyError, boto3.exceptions.Boto3Error) as e:
            logger.exception("✗ Error fetching market data for %s: %s", ticker, e)
            market_data_cache[ticker] = {}

    return market_data_cache


def get_market_price(
    ticker: str, date: datetime, market_data_cache: dict
) -> float | None:
    """Get market price from cached data only - no fallbacks."""
    date_str = date.date().isoformat()
    ticker_data = market_data_cache.get(ticker, {})
    day_data = ticker_data.get(date_str)

    if day_data:
        # Use random price between high and low if available
        if "high" in day_data and "low" in day_data:
            high = float(day_data["high"])
            low = float(day_data["low"])
            return round(random.uniform(low, high), 2)
        if "close" in day_data:
            return float(day_data["close"])

    # Return None if no real market data available
    return None


def is_trading_day(date: datetime, ticker: str, market_data_cache: dict) -> bool:
    """Check if there's market data available for the ticker on this date."""
    date_str = date.date().isoformat()
    ticker_data = market_data_cache.get(ticker, {})
    return date_str in ticker_data and ticker_data[date_str].get("close") is not None


def find_next_trading_date(
    current_date: datetime, tickers: list[str], market_data_cache: dict
) -> datetime:
    """Find the next date where market data is available for at least one ticker."""
    max_attempts = 30  # Don't search more than 30 days ahead
    attempts = 0

    while attempts < max_attempts:
        # Check if any ticker has market data on this date
        for ticker in tickers:
            if is_trading_day(current_date, ticker, market_data_cache):
                return current_date

        # Move to next day
        current_date += timedelta(days=1)
        attempts += 1

    # If no trading date found, return the current date anyway
    return current_date


def create_buy_transaction(
    ticker: str, shares: int, price: float, current_date: datetime
) -> dict[str, Any]:
    """Create a buy transaction."""
    return {
        "id": str(uuid.uuid4()),
        "user_id": "demo_1",
        "portfolio_id": "demo_1_portfolio_1",
        "type": "buy",
        "ticker": ticker,
        "shares": float(shares),
        "price": price,
        "timestamp": current_date.isoformat(),
        "notes": f"Buying {shares} shares of {ticker}",
    }


def create_sell_transaction(
    ticker: str, shares: int, price: float, current_date: datetime
) -> dict[str, Any]:
    """Create a sell transaction."""
    return {
        "id": str(uuid.uuid4()),
        "user_id": "demo_1",
        "portfolio_id": "demo_1_portfolio_1",
        "type": "sell",
        "ticker": ticker,
        "shares": float(shares),
        "price": price,
        "timestamp": current_date.isoformat(),
        "notes": f"Selling {shares} shares of {ticker}",
    }


def create_dividend_transaction(
    ticker: str, shares: int, dividend_per_share: float, current_date: datetime
) -> dict[str, Any]:
    """Create a dividend transaction."""
    return {
        "id": str(uuid.uuid4()),
        "user_id": "demo_1",
        "portfolio_id": "demo_1_portfolio_1",
        "type": "dividend",
        "ticker": ticker,
        "shares": float(shares),
        "price": dividend_per_share,
        "timestamp": current_date.isoformat(),
        "notes": f"Dividend payment for {shares} shares of {ticker}",
    }


def process_buy_transaction(
    ticker: str,
    current_date: datetime,
    cash: float,
    positions: dict[str, int],
    market_data_cache: dict,
) -> tuple[dict[str, Any] | None, float, dict[str, int]]:
    """Process a buy transaction and return updated state."""
    if cash <= MIN_CASH_BALANCE:
        return None, cash, positions

    price = get_market_price(ticker, current_date, market_data_cache)
    if price is None:
        return None, cash, positions

    max_shares = int(cash // price)
    if max_shares <= 0:
        return None, cash, positions

    shares = random.randint(1, min(max_shares, 100))
    total_amount = shares * price

    if cash < total_amount:
        return None, cash, positions

    transaction = create_buy_transaction(ticker, shares, price, current_date)
    new_cash = cash - total_amount
    new_positions = positions.copy()
    new_positions[ticker] += shares

    logger.info("Buy transaction: %d %s @ $%.2f", shares, ticker, price)
    return transaction, new_cash, new_positions


def process_sell_transaction(
    ticker: str,
    current_date: datetime,
    cash: float,
    positions: dict[str, int],
    market_data_cache: dict,
) -> tuple[dict[str, Any] | None, float, dict[str, int]]:
    """Process a sell transaction and return updated state."""
    if positions[ticker] <= 0:
        return None, cash, positions

    price = get_market_price(ticker, current_date, market_data_cache)
    if price is None:
        return None, cash, positions

    max_shares = positions[ticker]
    shares = random.randint(1, min(max_shares, 50))
    total_amount = shares * price

    transaction = create_sell_transaction(ticker, shares, price, current_date)
    new_cash = cash + total_amount
    new_positions = positions.copy()
    new_positions[ticker] -= shares

    logger.info("Sell transaction: %d %s @ $%.2f", shares, ticker, price)
    return transaction, new_cash, new_positions


def process_dividend_transaction(
    ticker: str,
    current_date: datetime,
    cash: float,
    positions: dict[str, int],
) -> tuple[dict[str, Any] | None, float, dict[str, int]]:
    """Process a dividend transaction and return updated state."""
    if positions[ticker] <= 0:
        return None, cash, positions

    dividend_per_share = round(random.uniform(0.1, 2.0), 2)
    shares = positions[ticker]
    total_dividend = shares * dividend_per_share

    transaction = create_dividend_transaction(
        ticker, shares, dividend_per_share, current_date
    )
    new_cash = cash + total_dividend

    logger.info(
        "Dividend transaction: %d %s @ $%.2f/share", shares, ticker, dividend_per_share
    )
    return transaction, new_cash, positions


def generate_transactions(
    tickers: list[str], start_date: str, end_date: str, max_transactions: int
) -> list[dict[str, Any]]:
    """Generate a series of valid transactions using real market data."""
    # Fetch all market data upfront
    market_data_cache = fetch_market_data_bulk(tickers, start_date, end_date)

    transactions = []

    # Initial cash deposit
    initial_cash_tx = {
        "id": str(uuid.uuid4()),
        "user_id": "demo_1",
        "portfolio_id": "demo_1_portfolio_1",
        "type": "cash_in",
        "ticker": "",
        "shares": 1.0,
        "price": 100000.0,
        "timestamp": f"{start_date}T09:30:00+00:00",
        "notes": "Initial investment capital",
    }
    transactions.append(initial_cash_tx)

    # Track portfolio state
    cash = 100000.0
    positions = dict.fromkeys(tickers, 0)

    # Parse dates
    start_dt = datetime.fromisoformat(start_date).replace(hour=9, minute=30, tzinfo=UTC)
    end_dt = datetime.fromisoformat(end_date).replace(hour=16, minute=0, tzinfo=UTC)

    current_date = start_dt
    transaction_count = 0

    logger.info(
        "Generating transactions from %s to %s for tickers: %s",
        start_date,
        end_date,
        tickers,
    )
    logger.info("Maximum transactions: %d", max_transactions)

    while current_date <= end_dt and transaction_count < max_transactions:
        # Randomly decide transaction type (weighted towards buys)
        tx_type = random.choices(["buy", "sell", "dividend"], weights=[0.6, 0.3, 0.1])[
            0
        ]
        ticker = random.choice(tickers)

        transaction = None
        if tx_type == "buy":
            transaction, cash, positions = process_buy_transaction(
                ticker, current_date, cash, positions, market_data_cache
            )
        elif tx_type == "sell":
            transaction, cash, positions = process_sell_transaction(
                ticker, current_date, cash, positions, market_data_cache
            )
        elif tx_type == "dividend":
            transaction, cash, positions = process_dividend_transaction(
                ticker, current_date, cash, positions
            )

        if transaction:
            transactions.append(transaction)
            transaction_count += 1

        # Move to next transaction date
        days_to_advance = random.randint(1, 30)
        current_date += timedelta(days=days_to_advance)
        current_date = find_next_trading_date(current_date, tickers, market_data_cache)
        current_date = current_date.replace(
            hour=random.randint(9, 15),
            minute=random.randint(30, 59),
            second=0,
            microsecond=0,
        )

    logger.info("Generated %d transactions", len(transactions))
    logger.info("Final cash balance: $%.2f", cash)
    logger.info("Final positions: %s", positions)

    return transactions


def main() -> None:
    """Main function with command line arguments."""
    parser = argparse.ArgumentParser(
        description="Generate realistic portfolio transactions"
    )
    parser.add_argument("--tickers", nargs="+", required=True, help="List of tickers")
    parser.add_argument("--start-date", required=True, help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end-date", required=True, help="End date (YYYY-MM-DD)")
    parser.add_argument(
        "--max-transactions",
        type=int,
        default=200,
        help="Maximum number of transactions",
    )
    parser.add_argument("--output-path", required=True, help="Output file path")

    args = parser.parse_args()

    transactions = generate_transactions(
        tickers=args.tickers,
        start_date=args.start_date,
        end_date=args.end_date,
        max_transactions=args.max_transactions,
    )

    # Write to output file
    output_path = Path(args.output_path)
    output_path.write_text(json.dumps(transactions, indent=4))
    logger.info("Transactions saved to: %s", output_path)


if __name__ == "__main__":
    main()
