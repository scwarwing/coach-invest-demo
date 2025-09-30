#!/usr/bin/env python3
"""
Refactored Position Pipeline Service

A Pythonic service for processing portfolio position snapshots.
Key improvements:
- Better type safety and error handling
- Batch operations for better performance
- Cleaner separation of concerns
- Modern Python patterns and best practices
"""

import logging
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

# Import domain models
try:
    from backend.shared.domain.portfolio import Position, Transaction
    from backend.shared.domain.value_objects import TransactionType
    from backend.shared.utils.modified_dietz import (
        CashFlow,
        ModifiedDietzCalculator,
        ReturnCalculation,
    )
except ImportError:
    from domain.portfolio import Position, Transaction
    from domain.value_objects import TransactionType
    from utils.modified_dietz import (
        CashFlow,
        ModifiedDietzCalculator,
    )

# Import services
try:
    from backend.shared.services.market_data import LambdaMarketDataService
    from backend.shared.services.transaction_loader import LambdaTransactionLoader
except ImportError:
    from market_data import LambdaMarketDataService
    from transaction_loader import LambdaTransactionLoader


# Configuration constants
@dataclass(frozen=True)
class PipelineConfig:
    """Configuration for the position pipeline."""

    # DynamoDB table names
    TRANSACTION_TABLE: str = "llm-investing-coach-dev-transaction"
    POSITION_SNAPSHOTS_TABLE: str = "llm-investing-coach-dev-position-snapshots"
    SYNTHETIC_PORTFOLIO_SNAPSHOTS_TABLE: str = (
        "llm-investing-coach-dev-synthetic-portfolio-snapshots"
    )
    MARKET_DATA_TABLE: str = "llm-investing-coach-dev-market-data"

    # GSI names
    PORTFOLIO_DATE_INDEX: str = "portfolio-date-index"
    TICKER_DATE_INDEX: str = "ticker-date-index"

    # Processing limits
    BATCH_SIZE: int = 25  # DynamoDB batch write limit (optimal for most cases)
    SMALL_BATCH_SIZE: int = 10  # Fallback batch size for throughput issues
    MAX_RETRIES: int = 3
    INTER_BATCH_DELAY: float = 0.01  # 10ms delay (reduced from 50ms)
    PARALLEL_BATCHES: int = 3  # Number of parallel batch operations

    # Date format
    DATE_FORMAT: str = "%Y-%m-%d"
    DATETIME_FORMAT: str = "%Y-%m-%dT%H:%M:%S%z"


@dataclass
class ProcessingMetrics:
    """Metrics for pipeline processing."""

    transactions_processed: int = 0
    transactions_persisted: int = 0
    transactions_failed: int = 0
    snapshots_generated: int = 0
    snapshots_persisted: int = 0
    snapshots_failed: int = 0
    tickers_processed: int = 0
    market_data_points: int = 0
    processing_start: datetime = field(default_factory=lambda: datetime.now(UTC))
    processing_end: datetime | None = None

    @property
    def processing_duration(self) -> timedelta | None:
        """Calculate processing duration."""
        if self.processing_end:
            return self.processing_end - self.processing_start
        return None

    def to_dict(self) -> dict:
        """Convert metrics to dictionary."""
        return {
            "transactions": {
                "processed": self.transactions_processed,
                "persisted": self.transactions_persisted,
                "failed": self.transactions_failed,
            },
            "snapshots": {
                "generated": self.snapshots_generated,
                "persisted": self.snapshots_persisted,
                "failed": self.snapshots_failed,
            },
            "tickers_processed": self.tickers_processed,
            "market_data_points": self.market_data_points,
            "processing_duration_seconds": (
                self.processing_duration.total_seconds()
                if self.processing_duration
                else None
            ),
        }


class PositionPipelineError(Exception):
    """Base exception for position pipeline errors."""


class MarketDataError(PositionPipelineError):
    """Exception for market data related errors."""


class TransactionProcessingError(PositionPipelineError):
    """Exception for transaction processing errors."""


class PositionPipeline:
    """
    Position tracking pipeline with modern Python patterns.

    This service orchestrates:
    - Transaction processing and persistence
    - Market data retrieval and caching
    - Daily position snapshot generation
    - Batch persistence operations
    """

    def __init__(
        self, config: PipelineConfig | None = None, logger: logging.Logger | None = None
    ) -> None:
        """
        Initialize the position pipeline.

        Args:
            config: Pipeline configuration (uses defaults if None)
            logger: Logger instance (creates default if None)
        """
        self.config = config or PipelineConfig()
        self.logger = logger or self._create_default_logger()

        # Initialize AWS resources
        self._dynamodb = boto3.resource("dynamodb")
        self._initialize_tables()

        # Initialize services
        self.transaction_loader = LambdaTransactionLoader(logger=self.logger)
        self.market_data_service = LambdaMarketDataService(
            market_data_table_name=self.config.MARKET_DATA_TABLE, logger=self.logger
        )

        self.logger.info("Position pipeline initialized")

    def _create_default_logger(self) -> logging.Logger:
        """Create a default logger if none provided."""
        logger = logging.getLogger(__name__)
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
        return logger

    def _initialize_tables(self) -> None:
        """Initialize DynamoDB table references."""
        self.transaction_table = self._dynamodb.Table(self.config.TRANSACTION_TABLE)
        self.position_snapshot_table = self._dynamodb.Table(
            self.config.POSITION_SNAPSHOTS_TABLE
        )
        self.synthetic_portfolio_snapshots_table = self._dynamodb.Table(
            self.config.SYNTHETIC_PORTFOLIO_SNAPSHOTS_TABLE
        )

    @contextmanager
    def _processing_context(self, portfolio_id: str, user_id: str):
        """Context manager for processing with metrics and error handling."""
        metrics = ProcessingMetrics()
        try:
            self.logger.info(
                "Starting pipeline processing for portfolio %s", portfolio_id
            )
            yield metrics
            metrics.processing_end = datetime.now(UTC)
            self.logger.info("Pipeline processing completed: %s", metrics.to_dict())
        except Exception as e:
            metrics.processing_end = datetime.now(UTC)
            self.logger.error("Pipeline processing failed: %s", e, exc_info=True)
            raise

    def process_transaction_series(
        self,
        transaction_data: list[dict],
        portfolio_id: str,
        user_id: str,
        synthetic_portfolio_id: str,
        end_date: str | None = None,
    ) -> dict:
        """
        Process a series of transactions through the complete pipeline.

        Args:
            transaction_data: List of transaction dictionaries
            portfolio_id: Portfolio identifier
            user_id: User identifier
            end_date: Optional end date (YYYY-MM-DD). Uses today if None.
            synthetic_portfolio_id: Optional synthetic portfolio ID for benchmarks

        Returns:
            Processing results with metrics
        """
        with self._processing_context(portfolio_id, user_id) as metrics:
            try:
                # Step 1: Process transactions
                transactions = self._process_transactions(
                    transaction_data, portfolio_id, user_id, metrics
                )

                # Step 2: Persist transactions (choose strategy based on data size)
                if len(transactions) > 500:
                    self.logger.info(
                        "Using high-performance persistence for %s transactions",
                        len(transactions),
                    )
                    self._persist_transactions_batch_high_performance(
                        transactions, metrics
                    )
                else:
                    self.logger.info(
                        "Using adaptive persistence for %s transactions",
                        len(transactions),
                    )
                    self._persist_transactions_batch(transactions, metrics)

                # Step 3: Extract metadata
                tickers, date_range = self._extract_processing_metadata(
                    transactions, end_date
                )
                metrics.tickers_processed = len(tickers)

                # Step 4: Load market data
                market_data = self._load_market_data_batch(tickers, date_range, metrics)

                # Step 5: Generate snapshots
                snapshots = self._generate_position_snapshots(
                    transactions,
                    market_data,
                    portfolio_id,
                    date_range,
                    synthetic_portfolio_id,
                    metrics,
                )

                # Step 6: Persist snapshots (choose strategy based on data size)
                if len(snapshots) > 1000:
                    self.logger.info(
                        "Using high-performance persistence for %s snapshots",
                        len(snapshots),
                    )
                    self._persist_snapshots_batch_high_performance(
                        snapshots, portfolio_id, metrics
                    )
                else:
                    self.logger.info(
                        "Using adaptive persistence for %s snapshots", len(snapshots)
                    )
                    self._persist_snapshots_batch(snapshots, portfolio_id, metrics)

                return self._create_success_response(
                    portfolio_id, user_id, metrics, date_range, end_date
                )

            except Exception as e:
                return self._create_error_response(portfolio_id, user_id, str(e))

    def _process_transactions(
        self,
        transaction_data: list[dict],
        portfolio_id: str,
        user_id: str,
        metrics: ProcessingMetrics,
    ) -> list[Transaction]:
        """Process raw transaction data with error handling."""
        try:
            transactions = self.transaction_loader.load_transactions(
                transaction_data, user_id, portfolio_id
            )
            metrics.transactions_processed = len(transactions)
            self.logger.info("Processed %s transactions", len(transactions))
            return transactions
        except Exception as e:
            msg = f"Failed to process transactions: {e}"
            raise TransactionProcessingError(msg) from e

    def _persist_transactions_batch(
        self, transactions: list[Transaction], metrics: ProcessingMetrics
    ) -> None:
        """Persist transactions using batch operations with throughput handling."""
        if not transactions:
            return

        success_count = 0
        error_count = 0

        # Process in batches using generator with rate limiting
        for batch_num, batch in enumerate(
            self._batch_items_generator(transactions, self.config.BATCH_SIZE)
        ):
            batch_items = list(batch)  # Convert generator to list for retry logic

            # Add small delay between batches to avoid overwhelming DynamoDB
            if batch_num > 0:
                import time

                time.sleep(0.05)  # 50ms delay between batches

            # Attempt to persist batch with exponential backoff
            batch_success = self._persist_transaction_batch_with_backoff(
                batch_items, batch_num
            )

            if batch_success:
                success_count += len(batch_items)
            else:
                error_count += len(batch_items)

        metrics.transactions_persisted = success_count
        metrics.transactions_failed = error_count

        self.logger.info(
            "Transaction persistence: %s success, %s errors", success_count, error_count
        )

    def _persist_transaction_batch_with_backoff(
        self, batch_items: list[Transaction], batch_num: int
    ) -> bool:
        """
        Persist a transaction batch with exponential backoff for throughput exceptions.

        Args:
            batch_items: List of transactions to persist
            batch_num: Batch number for logging

        Returns:
            True if successful, False otherwise
        """
        import random
        import time

        from botocore.exceptions import ClientError

        max_retries = 5
        base_delay = 0.1  # Start with 100ms
        max_delay = 30.0  # Cap at 30 seconds

        for attempt in range(max_retries + 1):
            try:
                with self.transaction_table.batch_writer() as batch_writer:
                    for transaction in batch_items:
                        item = self._transaction_to_dynamodb_item(transaction)
                        batch_writer.put_item(Item=item)

                # Success - log if this was a retry
                if attempt > 0:
                    self.logger.info(
                        "Transaction batch %s succeeded after %s retries",
                        batch_num,
                        attempt,
                    )

                return True

            except ClientError as e:
                error_code = e.response["Error"]["Code"]

                if error_code == "ProvisionedThroughputExceededException":
                    if attempt < max_retries:
                        # Calculate delay with exponential backoff and jitter
                        delay = min(base_delay * (2**attempt), max_delay)
                        jitter = random.uniform(0, delay * 0.1)  # Add up to 10% jitter
                        total_delay = delay + jitter

                        self.logger.warning(
                            "Transaction batch %s hit throughput limit (attempt %s/%s), retrying in %ss",
                            batch_num,
                            attempt + 1,
                            max_retries + 1,
                            total_delay,
                        )

                        time.sleep(total_delay)
                        continue
                    self.logger.exception(
                        "Transaction batch %s failed after %s retries due to throughput limits",
                        batch_num,
                        max_retries,
                    )
                    return False
                # Non-throughput error - don't retry
                self.logger.exception(
                    "Transaction batch %s failed with non-retryable error: %s",
                    batch_num,
                    e,
                )
                return False

            except Exception as e:
                # Unexpected error - don't retry
                self.logger.exception(
                    "Transaction batch %s failed with unexpected error: %s",
                    batch_num,
                    e,
                )
                return False

        return False

    def _extract_processing_metadata(
        self, transactions: list[Transaction], end_date_override: str | None = None
    ) -> tuple[set[str], tuple[str, str]]:
        """Extract tickers and date range from transactions."""
        if not transactions:
            msg = "No transactions provided"
            raise ValueError(msg)

        # Extract unique tickers (exclude cash transactions)
        tickers = {
            tx.ticker
            for tx in transactions
            if tx.ticker
            and tx.type not in {TransactionType.CASH_IN, TransactionType.CASH_OUT}
        }

        # Calculate date range
        timestamps = [tx.timestamp for tx in transactions]
        start_date = min(timestamps).strftime(self.config.DATE_FORMAT)
        last_transaction_date = max(timestamps).strftime(self.config.DATE_FORMAT)

        # Determine end date
        if end_date_override:
            end_date = end_date_override
            self.logger.info("Using provided end_date: %s", end_date)
        else:
            today = datetime.now(UTC).strftime(self.config.DATE_FORMAT)
            end_date = max(last_transaction_date, today)
            self.logger.info("Auto-extending to today: %s", end_date)

        return tickers, (start_date, end_date)

    def _load_market_data_batch(
        self, tickers: set[str], date_range: tuple[str, str], metrics: ProcessingMetrics
    ) -> dict[str, dict[str, dict]]:
        """Load market data for all tickers efficiently."""
        start_date, end_date = date_range

        # Use generator to load market data and collect results
        market_data_gen = self._load_market_data_generator(
            tickers, start_date, end_date
        )
        market_data = dict(market_data_gen)

        # Calculate total data points
        total_data_points = sum(
            len(ticker_data) for ticker_data in market_data.values()
        )
        metrics.market_data_points = total_data_points
        return market_data

    def _load_market_data_generator(
        self, tickers: set[str], start_date: str, end_date: str
    ) -> Iterator[tuple[str, dict]]:
        """Generator that yields market data for tickers one at a time."""
        for ticker in tickers:
            try:
                ticker_data = self.market_data_service.fetch_historical_data_lambda(
                    ticker, start_date, end_date
                )
                self.logger.debug(
                    "Loaded %s data points for %s", len(ticker_data), ticker
                )
                yield ticker, ticker_data
            except Exception as e:
                self.logger.exception(
                    "Failed to load market data for %s: %s", ticker, e
                )
                yield ticker, {}

    def _generate_position_snapshots(
        self,
        transactions: list[Transaction],
        market_data: dict[str, dict[str, dict]],
        portfolio_id: str,
        date_range: tuple[str, str],
        synthetic_portfolio_id: str,
        metrics: ProcessingMetrics,
    ) -> list[dict]:
        """Generate position snapshots with efficient algorithms."""
        # Use generator to create snapshots and collect them
        snapshots = list(
            self._generate_snapshots_generator(
                transactions,
                market_data,
                portfolio_id,
                date_range,
                synthetic_portfolio_id,
            )
        )

        # Calculate daily returns in batch
        snapshots = self._calculate_daily_returns(snapshots, transactions)

        metrics.snapshots_generated = len(snapshots)
        self.logger.info("Generated %s position snapshots", len(snapshots))
        return snapshots

    def _generate_snapshots_generator(
        self,
        transactions: list[Transaction],
        market_data: dict[str, dict[str, dict]],
        portfolio_id: str,
        date_range: tuple[str, str],
        synthetic_portfolio_id: str,
    ) -> Iterator[dict]:
        """Generator that yields position snapshots one at a time to save memory."""
        start_date, end_date = date_range

        # Track last holding dates across processing
        ticker_last_holding_dates = {}

        # Generate date range iterator
        for current_date in self._date_range_iterator(start_date, end_date):
            date_str = current_date.strftime(self.config.DATE_FORMAT)

            # Skip dates without market data
            if not self._has_market_data_for_date(market_data, date_str):
                continue

            try:
                # Calculate positions for this date
                self.logger.info(
                    "Calculating positions for %s with synthetic_portfolio_id: %s",
                    date_str,
                    synthetic_portfolio_id,
                )
                daily_positions = self._calculate_positions_for_date(
                    transactions, market_data, date_str, synthetic_portfolio_id
                )

                # Update last holding dates
                self._update_last_holding_dates(
                    daily_positions, ticker_last_holding_dates, current_date
                )

                # Get benchmark weights
                benchmark_weights = self._get_benchmark_weights(
                    portfolio_id, date_str, synthetic_portfolio_id
                )

                # Calculate position weights
                daily_positions = self._calculate_position_weights(
                    daily_positions, benchmark_weights
                )

                # Yield snapshots one at a time
                for position in daily_positions.values():
                    snapshot = self._position_to_snapshot_item(
                        position, portfolio_id, date_str
                    )
                    yield snapshot

            except Exception as e:
                self.logger.exception(
                    "Failed to generate snapshot for %s: %s", date_str, e
                )

    def _date_range_iterator(
        self, start_date: str, end_date: str
    ) -> Iterator[datetime]:
        """Generate date range iterator."""
        current = datetime.strptime(start_date, self.config.DATE_FORMAT).replace(
            tzinfo=UTC
        )
        end = datetime.strptime(end_date, self.config.DATE_FORMAT).replace(tzinfo=UTC)

        while current <= end:
            yield current
            current += timedelta(days=1)

    def _has_market_data_for_date(self, market_data: dict, date_str: str) -> bool:
        """Check if market data exists for any ticker on the given date."""
        for ticker_data in market_data.values():
            if date_str in ticker_data:
                price_data = ticker_data[date_str]
                try:
                    price = self._extract_price_from_data(price_data)
                    if price > 0:
                        return True
                except (ValueError, TypeError):
                    continue
        return False

    def _extract_price_from_data(self, price_data: dict) -> float:
        """Extract price from market data with multiple format support."""
        price_fields = ["close", "Close", "close_price", "current_price"]
        for field in price_fields:
            if field in price_data:
                return float(price_data[field])
        msg = "No valid price field found"
        raise ValueError(msg)

    def _calculate_positions_for_date(
        self,
        transactions: list[Transaction],
        market_data: dict,
        date_str: str,
        synthetic_portfolio_id: str | None,
    ) -> dict[str, Position]:
        """Calculate positions for a date with efficient algorithms."""
        target_date = (
            datetime.strptime(date_str, self.config.DATE_FORMAT)
            .replace(tzinfo=UTC)
            .date()
        )

        # Filter relevant transactions using generator
        relevant_transactions = list(
            self._filter_relevant_transactions(transactions, target_date)
        )

        if not relevant_transactions:
            return {}

        # Group transactions by ticker using defaultdict
        ticker_transactions = defaultdict(list)
        for tx in relevant_transactions:
            ticker_transactions[tx.ticker].append(tx)

        # Calculate positions using generator and collect results
        positions_gen = self._calculate_positions_generator(
            ticker_transactions, market_data, date_str, synthetic_portfolio_id
        )
        return dict(positions_gen)

    def _filter_relevant_transactions(
        self, transactions: list[Transaction], target_date
    ) -> Iterator[Transaction]:
        """Generator that yields relevant transactions for memory efficiency."""
        for tx in transactions:
            if (
                tx.timestamp.date() <= target_date
                and tx.ticker
                and tx.type not in {TransactionType.CASH_IN, TransactionType.CASH_OUT}
            ):
                yield tx

    def _calculate_positions_generator(
        self,
        ticker_transactions: dict,
        market_data: dict,
        date_str: str,
        synthetic_portfolio_id: str,
    ) -> Iterator[tuple[str, Position]]:
        """Generator that yields calculated positions one at a time."""
        for ticker, txs in ticker_transactions.items():
            try:
                position = self._calculate_single_position(
                    ticker, txs, market_data, date_str, synthetic_portfolio_id
                )
                if position and position.shares > 0:
                    self.logger.info(
                        "Created position for %s with synthetic_portfolio_id: %s",
                        ticker,
                        position.synthetic_portfolio_id,
                    )
                    yield ticker, position
            except Exception as e:
                self.logger.exception(
                    "Failed to calculate position for %s: %s", ticker, e
                )

    def _calculate_single_position(
        self,
        ticker: str,
        transactions: list[Transaction],
        market_data: dict,
        date_str: str,
        synthetic_portfolio_id: str,
    ) -> Position | None:
        """Calculate single position with efficient logic."""
        # Initialize position state
        total_shares = 0.0
        total_invested = 0.0
        realized_gains = 0.0
        realized_losses = 0.0

        # Process transactions chronologically (already sorted by caller)
        sorted_txs = sorted(transactions, key=lambda x: x.timestamp)

        for tx in sorted_txs:
            if tx.type == TransactionType.BUY:
                total_shares += tx.shares
                total_invested += tx.shares * tx.price
            elif tx.type == TransactionType.SELL:
                if total_shares > 0:
                    # FIFO accounting
                    avg_cost = total_invested / total_shares
                    sold_cost = tx.shares * avg_cost
                    sold_proceeds = tx.shares * tx.price

                    # Update position
                    total_shares -= tx.shares
                    total_invested -= sold_cost

                    # Track realized P&L
                    gain_loss = sold_proceeds - sold_cost
                    if gain_loss > 0:
                        realized_gains += gain_loss
                    else:
                        realized_losses += abs(gain_loss)

        # Skip zero positions
        if total_shares <= 0:
            return None

        # Get current price
        current_price = self._get_current_price(ticker, market_data, date_str)
        if current_price <= 0:
            return None

        # Calculate metrics
        avg_cost = total_invested / total_shares if total_shares > 0 else 0.0
        market_value = total_shares * current_price
        unrealized_gain_loss = market_value - total_invested

        # Create position
        return Position(
            ticker=ticker,
            shares=total_shares,
            avg_cost=avg_cost,
            total_invested=total_invested,
            current_price=current_price,
            trading_date=datetime.strptime(date_str, self.config.DATE_FORMAT)
            .replace(tzinfo=UTC)
            .replace(tzinfo=UTC),
            realized_gains=realized_gains,
            realized_losses=realized_losses,
            unrealized_gains=max(0, unrealized_gain_loss),
            unrealized_losses=max(0, -unrealized_gain_loss),
            position_weight=0.0,  # Will be calculated later
            benchmark_weight=0.0,  # Will be set later
            active_return_contribution=0.0,
            active_risk_contribution=0.0,
            daily_return=0.0,  # Will be calculated later
            cumulative_return=unrealized_gain_loss / total_invested
            if total_invested > 0
            else 0.0,
            synthetic_portfolio_id=synthetic_portfolio_id,
            last_holding_date=None,  # Will be set in main loop
        )

    def _get_current_price(
        self, ticker: str, market_data: dict, date_str: str
    ) -> float:
        """Get current price for ticker on date with fallback logic."""
        if ticker not in market_data:
            return 0.0

        ticker_data = market_data[ticker]

        # Try exact date first
        if date_str in ticker_data:
            try:
                return self._extract_price_from_data(ticker_data[date_str])
            except (ValueError, TypeError):
                pass

        # Fallback to most recent price before this date
        available_dates = sorted([d for d in ticker_data if d <= date_str])
        if available_dates:
            try:
                return self._extract_price_from_data(ticker_data[available_dates[-1]])
            except (ValueError, TypeError):
                pass

        return 0.0

    def _update_last_holding_dates(
        self,
        positions: dict[str, Position],
        ticker_last_holding_dates: dict[str, datetime],
        current_date: datetime,
    ) -> None:
        """Update last holding dates for positions."""
        for ticker, position in positions.items():
            if position.shares > 0:
                ticker_last_holding_dates[ticker] = current_date.replace(tzinfo=UTC)

            # Set the last holding date on the position
            position.last_holding_date = ticker_last_holding_dates.get(ticker)

    def _get_benchmark_weights(
        self, portfolio_id: str, date_str: str, synthetic_portfolio_id: str | None
    ) -> dict[str, float]:
        """Get benchmark weights from synthetic portfolio."""
        self.logger.info(
            "Getting benchmark weights: portfolio_id=%s, date=%s, synthetic_id=%s",
            portfolio_id,
            date_str,
            synthetic_portfolio_id,
        )

        if not synthetic_portfolio_id:
            self.logger.info("No synthetic_portfolio_id provided for benchmark weights")
            return {}

        try:
            # Use simple date format for synthetic portfolio query (after table recreation)
            # The synthetic portfolio snapshots now store trading_date as YYYY-MM-DD format
            response = self.synthetic_portfolio_snapshots_table.query(
                KeyConditionExpression=Key("synthetic_portfolio_id").eq(
                    synthetic_portfolio_id
                )
                & Key("trading_date").eq(date_str)
            )

            items = response.get("Items", [])
            if items:
                target_weights = items[0].get("target_position_weights", {})
                return {
                    ticker: float(weight) for ticker, weight in target_weights.items()
                }
            self.logger.info(
                "No benchmark weights found for %s on %s",
                synthetic_portfolio_id,
                date_str,
            )

            return {}

        except Exception as e:
            self.logger.exception(
                "Failed to get benchmark weights for %s on %s: %s",
                synthetic_portfolio_id,
                date_str,
                e,
            )
            return {}

    def _calculate_position_weights(
        self, positions: dict[str, Position], benchmark_weights: dict[str, float]
    ) -> dict[str, Position]:
        """Calculate position weights and active metrics."""
        if not positions:
            return positions

        # Calculate total portfolio value
        total_market_value = sum(pos.market_value for pos in positions.values())
        if total_market_value <= 0:
            return positions

        # Update positions with weights
        updated_positions = {}
        for ticker, position in positions.items():
            benchmark_weight = benchmark_weights.get(ticker, 0.0)

            # Skip zero positions with zero benchmark weight
            if position.shares <= 0 and benchmark_weight <= 0:
                continue

            position_weight = position.market_value / total_market_value
            active_weight = position_weight - benchmark_weight
            active_return_contribution = active_weight * position.cumulative_return

            # Create updated position (Pydantic requires new instance)
            updated_position = Position(
                ticker=position.ticker,
                shares=position.shares,
                avg_cost=position.avg_cost,
                total_invested=position.total_invested,
                current_price=position.current_price,
                trading_date=position.trading_date,
                realized_gains=position.realized_gains,
                realized_losses=position.realized_losses,
                unrealized_gains=position.unrealized_gains,
                unrealized_losses=position.unrealized_losses,
                position_weight=position_weight,
                benchmark_weight=benchmark_weight,
                active_return_contribution=active_return_contribution,
                active_risk_contribution=position.active_risk_contribution,
                daily_return=position.daily_return,
                cumulative_return=position.cumulative_return,
                synthetic_portfolio_id=position.synthetic_portfolio_id,
                last_holding_date=position.last_holding_date,
            )

            updated_positions[ticker] = updated_position

        return updated_positions

    def _calculate_daily_returns(
        self, snapshots: list[dict], transactions: list[Transaction]
    ) -> list[dict]:
        """Calculate daily returns with efficient algorithms using optimized Modified Dietz."""
        if not snapshots:
            return snapshots

        # Group snapshots by ticker and sort by date
        ticker_snapshots = defaultdict(list)
        for snapshot in snapshots:
            ticker_snapshots[snapshot["ticker"]].append(snapshot)

        # Sort each ticker's snapshots by date
        for ticker_snaps in ticker_snapshots.values():
            ticker_snaps.sort(key=lambda x: x["trading_date"])

        # Pre-group transactions by ticker and date for efficient lookup
        tx_lookup = self._build_transaction_lookup(transactions)

        # Use optimized batch calculation for better performance
        return list(
            self._calculate_returns_optimized_generator(ticker_snapshots, tx_lookup)
        )

    def _build_transaction_lookup(self, transactions: list[Transaction]) -> dict:
        """Build transaction lookup dictionary using generator for memory efficiency."""
        tx_lookup = defaultdict(lambda: defaultdict(list))
        for tx in transactions:
            date_key = tx.timestamp.date().strftime(self.config.DATE_FORMAT)
            tx_lookup[tx.ticker][date_key].append(tx)
        return tx_lookup

    def _calculate_returns_optimized_generator(
        self, ticker_snapshots: dict, tx_lookup: dict
    ) -> Iterator[dict]:
        """
        Optimized generator that yields snapshots with calculated daily returns.

        This version uses the ModifiedDietzCalculator utility for better performance
        and processes each ticker's time series efficiently.
        """
        # Initialize the Modified Dietz calculator once
        if not hasattr(self, "_dietz_calculator"):
            self._dietz_calculator = ModifiedDietzCalculator(end_of_day_assumption=True)

        for ticker, ticker_snaps in ticker_snapshots.items():
            if not ticker_snaps:
                continue

            # Process this ticker's time series using the optimized calculator
            try:
                # Build market values and cash flows for this ticker
                market_values = {}
                cash_flows_by_date = defaultdict(list)

                for snapshot in ticker_snaps:
                    # Parse trading date
                    trading_date = snapshot["trading_date"]
                    if "T" in trading_date:
                        snapshot_date = (
                            datetime.strptime(trading_date, self.config.DATETIME_FORMAT)
                            .replace(tzinfo=UTC)
                            .date()
                        )
                    else:
                        snapshot_date = (
                            datetime.strptime(trading_date, self.config.DATE_FORMAT)
                            .replace(tzinfo=UTC)
                            .date()
                        )

                    # Calculate market value
                    shares = float(snapshot["shares"])
                    price = float(snapshot["current_price"])
                    market_values[snapshot_date] = shares * price

                    # Get cash flows for this date
                    date_key = snapshot_date.strftime(self.config.DATE_FORMAT)
                    day_transactions = tx_lookup[ticker].get(date_key, [])

                    for tx in day_transactions:
                        if tx.type.value == "buy":
                            cash_flows_by_date[snapshot_date].append(
                                CashFlow(
                                    date=snapshot_date,
                                    amount=tx.shares * tx.price,
                                    weight=0.0,
                                )
                            )
                        elif tx.type.value == "sell":
                            cash_flows_by_date[snapshot_date].append(
                                CashFlow(
                                    date=snapshot_date,
                                    amount=-(tx.shares * tx.price),
                                    weight=0.0,
                                )
                            )

                # Get date range
                dates = sorted(market_values.keys())
                if not dates:
                    continue

                start_date, end_date = dates[0], dates[-1]

                # Calculate returns using the optimized generator
                return_calculations = list(
                    self._dietz_calculator.calculate_returns_series(
                        market_values, cash_flows_by_date, start_date, end_date
                    )
                )

                # Map results back to snapshots
                return_by_date = {
                    calc.date: calc.daily_return for calc in return_calculations
                }

                for snapshot in ticker_snaps:
                    trading_date = snapshot["trading_date"]
                    if "T" in trading_date:
                        snapshot_date = (
                            datetime.strptime(trading_date, self.config.DATETIME_FORMAT)
                            .replace(tzinfo=UTC)
                            .date()
                        )
                    else:
                        snapshot_date = (
                            datetime.strptime(trading_date, self.config.DATE_FORMAT)
                            .replace(tzinfo=UTC)
                            .date()
                        )

                    daily_return = return_by_date.get(snapshot_date, 0.0)
                    snapshot["daily_return"] = Decimal(str(daily_return))

                    yield snapshot

            except Exception as e:
                self.logger.exception(
                    "Error in optimized return calculation for ticker %s: %s", ticker, e
                )
                # Fallback to individual calculation
                for i, snapshot in enumerate(ticker_snaps):
                    if i == 0:
                        snapshot["daily_return"] = Decimal("0.0")
                    else:
                        daily_return = self._calculate_single_daily_return(
                            snapshot, ticker_snaps[i - 1], tx_lookup[ticker]
                        )
                        snapshot["daily_return"] = Decimal(str(daily_return))

                    yield snapshot

    def _calculate_single_daily_return(
        self,
        current_snapshot: dict,
        previous_snapshot: dict,
        ticker_transactions: dict[str, list[Transaction]],
    ) -> float:
        """
        Calculate daily return for a single position using optimized Modified Dietz method.

        This method now uses the shared ModifiedDietzCalculator utility for
        consistent and efficient calculation across position and portfolio levels.

        Args:
            current_snapshot: Current day position snapshot
            previous_snapshot: Previous day position snapshot
            ticker_transactions: Transactions for this ticker by date

        Returns:
            Daily return using Modified Dietz method
        """
        try:
            # Extract values
            current_shares = float(current_snapshot["shares"])
            previous_shares = float(previous_snapshot["shares"])
            current_price = float(current_snapshot["current_price"])
            previous_price = float(previous_snapshot["current_price"])

            # Calculate market values
            current_value = current_shares * current_price
            previous_value = previous_shares * previous_price

            # Get trading date
            trading_date = current_snapshot["trading_date"]
            if "T" in trading_date:
                snapshot_date = (
                    datetime.strptime(trading_date, self.config.DATETIME_FORMAT)
                    .replace(tzinfo=UTC)
                    .date()
                )
            else:
                snapshot_date = (
                    datetime.strptime(trading_date, self.config.DATE_FORMAT)
                    .replace(tzinfo=UTC)
                    .date()
                )

            # Build cash flows for the day
            cash_flows = []
            if current_shares != previous_shares:
                date_key = snapshot_date.strftime(self.config.DATE_FORMAT)
                day_transactions = ticker_transactions.get(date_key, [])

                for tx in day_transactions:
                    if tx.type.value == "buy":
                        # Cash outflow (negative) for purchases
                        cash_flows.append(
                            CashFlow(
                                date=snapshot_date,
                                amount=-(tx.shares * tx.price),
                                weight=0.0,  # End-of-day assumption
                            )
                        )
                    elif tx.type.value == "sell":
                        # Cash inflow (positive) for sales
                        cash_flows.append(
                            CashFlow(
                                date=snapshot_date,
                                amount=tx.shares * tx.price,
                                weight=0.0,  # End-of-day assumption
                            )
                        )

            # Use the optimized Modified Dietz calculator
            if not hasattr(self, "_dietz_calculator"):
                self._dietz_calculator = ModifiedDietzCalculator(
                    end_of_day_assumption=True
                )

            # Get previous date for calculation
            previous_trading_date = previous_snapshot["trading_date"]
            if "T" in previous_trading_date:
                previous_date = (
                    datetime.strptime(
                        previous_trading_date, self.config.DATETIME_FORMAT
                    )
                    .replace(tzinfo=UTC)
                    .date()
                )
            else:
                previous_date = (
                    datetime.strptime(previous_trading_date, self.config.DATE_FORMAT)
                    .replace(tzinfo=UTC)
                    .date()
                )

            # Calculate daily return using the utility
            return self._dietz_calculator._calculate_single_day_return(
                current_date=snapshot_date,
                previous_date=previous_date,
                current_value=current_value,
                previous_value=previous_value,
                cash_flows=cash_flows,
            )

        except Exception as e:
            self.logger.exception(
                "Failed to calculate Modified Dietz daily return: %s", e
            )
            return 0.0

    def _persist_snapshots_batch(
        self, snapshots: list[dict], portfolio_id: str, metrics: ProcessingMetrics
    ) -> None:
        """Persist snapshots using adaptive batch operations with smart throughput handling."""
        if not snapshots:
            return

        success_count = 0
        error_count = 0
        throughput_issues = 0

        # Use generator to enhance snapshots
        enhanced_snapshots_gen = self._enhance_snapshots_generator(
            snapshots, portfolio_id
        )
        enhanced_snapshots = list(
            enhanced_snapshots_gen
        )  # Convert to list for adaptive batching

        # Start with optimal batch size, adapt if needed
        current_batch_size = self.config.BATCH_SIZE
        batch_num = 0
        i = 0

        while i < len(enhanced_snapshots):
            # Get current batch
            batch_items = enhanced_snapshots[i : i + current_batch_size]

            # Add minimal delay only if we've had throughput issues
            if batch_num > 0 and throughput_issues > 0:
                import time

                time.sleep(self.config.INTER_BATCH_DELAY)

            # Attempt to persist batch
            batch_result = self._persist_batch_with_adaptive_backoff(
                batch_items, batch_num
            )

            if batch_result["success"]:
                success_count += len(batch_items)
                i += current_batch_size

                # If we had reduced batch size due to throughput issues, try to increase it back
                if (
                    current_batch_size < self.config.BATCH_SIZE
                    and throughput_issues == 0
                ):
                    current_batch_size = min(
                        current_batch_size * 2, self.config.BATCH_SIZE
                    )
                    self.logger.info(
                        "Increasing batch size back to %s", current_batch_size
                    )

            elif batch_result["throughput_exceeded"]:
                throughput_issues += 1

                # Reduce batch size if we hit throughput limits
                if current_batch_size > self.config.SMALL_BATCH_SIZE:
                    current_batch_size = self.config.SMALL_BATCH_SIZE
                    self.logger.warning(
                        "Reducing batch size to %s due to throughput limits",
                        current_batch_size,
                    )
                    continue  # Retry with smaller batch
                # Even small batches are failing - give up on this batch
                error_count += len(batch_items)
                i += current_batch_size
            else:
                # Non-throughput error - skip this batch
                error_count += len(batch_items)
                i += current_batch_size

            batch_num += 1

        metrics.snapshots_persisted = success_count
        metrics.snapshots_failed = error_count

        self.logger.info(
            "Snapshot persistence: %s success, %s errors, %s throughput issues",
            success_count,
            error_count,
            throughput_issues,
        )

    def _persist_snapshots_batch_high_performance(
        self, snapshots: list[dict], portfolio_id: str, metrics: ProcessingMetrics
    ) -> None:
        """
        High-performance batch persistence using concurrent processing.
        Use this for large datasets (>1000 items) when throughput is not an issue.
        """
        if not snapshots:
            return

        import concurrent.futures
        import threading

        success_count = 0
        error_count = 0
        lock = threading.Lock()

        # Use generator to enhance snapshots
        enhanced_snapshots_gen = self._enhance_snapshots_generator(
            snapshots, portfolio_id
        )
        enhanced_snapshots = list(enhanced_snapshots_gen)

        # Create batches for parallel processing
        batches = []
        for i in range(0, len(enhanced_snapshots), self.config.BATCH_SIZE):
            batches.append(enhanced_snapshots[i : i + self.config.BATCH_SIZE])

        def process_batch(batch_data) -> bool | None:
            batch_items, batch_num = batch_data
            nonlocal success_count, error_count

            try:
                with self.position_snapshot_table.batch_writer() as batch_writer:
                    for snapshot in batch_items:
                        batch_writer.put_item(Item=snapshot)

                with lock:
                    success_count += len(batch_items)

                return True

            except Exception as e:
                self.logger.exception(
                    "High-performance batch %s failed: %s", batch_num, e
                )
                with lock:
                    error_count += len(batch_items)
                return False

        # Process batches in parallel
        batch_data = [(batch, i) for i, batch in enumerate(batches)]

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=self.config.PARALLEL_BATCHES
        ) as executor:
            futures = [executor.submit(process_batch, data) for data in batch_data]
            concurrent.futures.wait(futures)

        metrics.snapshots_persisted = success_count
        metrics.snapshots_failed = error_count

        self.logger.info(
            "High-performance persistence: %s success, %s errors",
            success_count,
            error_count,
        )

    def _persist_batch_with_adaptive_backoff(
        self, batch_items: list[dict], batch_num: int
    ) -> dict[str, any]:
        """
        Persist a batch with adaptive backoff for throughput exceptions.

        Args:
            batch_items: List of items to persist
            batch_num: Batch number for logging

        Returns:
            Dict with success status and error type
        """
        import random
        import time

        from botocore.exceptions import ClientError

        max_retries = 3  # Reduced retries for faster failure detection
        base_delay = 0.05  # Start with 50ms (reduced)
        max_delay = 5.0  # Cap at 5 seconds (reduced)

        for attempt in range(max_retries + 1):
            try:
                with self.position_snapshot_table.batch_writer() as batch_writer:
                    for snapshot in batch_items:
                        batch_writer.put_item(Item=snapshot)

                # Success - log if this was a retry
                if attempt > 0:
                    self.logger.info(
                        "Batch %s succeeded after %s retries", batch_num, attempt
                    )

                return {"success": True, "throughput_exceeded": False}

            except ClientError as e:
                error_code = e.response["Error"]["Code"]

                if error_code == "ProvisionedThroughputExceededException":
                    if attempt < max_retries:
                        # Calculate delay with exponential backoff and jitter
                        delay = min(base_delay * (2**attempt), max_delay)
                        jitter = random.uniform(0, delay * 0.1)  # Add up to 10% jitter
                        total_delay = delay + jitter

                        self.logger.warning(
                            "Batch %s hit throughput limit (attempt %s/%s), retrying in %ss",
                            batch_num,
                            attempt + 1,
                            max_retries + 1,
                            total_delay,
                        )

                        time.sleep(total_delay)
                        continue
                    self.logger.exception(
                        "Batch %s failed after %s retries due to throughput limits",
                        batch_num,
                        max_retries,
                    )
                    return {"success": False, "throughput_exceeded": True}
                # Non-throughput error - don't retry
                self.logger.exception(
                    "Batch %s failed with non-retryable error: %s", batch_num, e
                )
                return {"success": False, "throughput_exceeded": False}

            except Exception as e:
                # Unexpected error - don't retry
                self.logger.exception(
                    "Batch %s failed with unexpected error: %s", batch_num, e
                )
                return {"success": False, "throughput_exceeded": False}

        return {"success": False, "throughput_exceeded": True}

    def _persist_transactions_batch_high_performance(
        self, transactions: list[Transaction], metrics: ProcessingMetrics
    ) -> None:
        """
        High-performance transaction persistence using concurrent processing.
        """
        if not transactions:
            return

        import concurrent.futures
        import threading

        success_count = 0
        error_count = 0
        lock = threading.Lock()

        # Create batches for parallel processing
        batches = []
        for i in range(0, len(transactions), self.config.BATCH_SIZE):
            batches.append(transactions[i : i + self.config.BATCH_SIZE])

        def process_transaction_batch(batch_data) -> bool | None:
            batch_items, batch_num = batch_data
            nonlocal success_count, error_count

            try:
                with self.transaction_table.batch_writer() as batch_writer:
                    for transaction in batch_items:
                        item = self._transaction_to_dynamodb_item(transaction)
                        batch_writer.put_item(Item=item)

                with lock:
                    success_count += len(batch_items)

                return True

            except Exception as e:
                self.logger.exception(
                    "High-performance transaction batch %s failed: %s", batch_num, e
                )
                with lock:
                    error_count += len(batch_items)
                return False

        # Process batches in parallel
        batch_data = [(batch, i) for i, batch in enumerate(batches)]

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=self.config.PARALLEL_BATCHES
        ) as executor:
            futures = [
                executor.submit(process_transaction_batch, data) for data in batch_data
            ]
            concurrent.futures.wait(futures)

        metrics.transactions_persisted = success_count
        metrics.transactions_failed = error_count

        self.logger.info(
            "High-performance transaction persistence: %s success, %s errors",
            success_count,
            error_count,
        )

    def _enhance_snapshots_generator(
        self, snapshots: list[dict], portfolio_id: str
    ) -> Iterator[dict]:
        """Generator that yields enhanced snapshots with composite keys."""
        for snapshot in snapshots:
            yield {
                **snapshot,
                "portfolio_ticker_key": f"{portfolio_id}#{snapshot['ticker']}",
                "portfolio_id": portfolio_id,
            }

    def _position_to_snapshot_item(
        self, position: Position, portfolio_id: str, date_str: str
    ) -> dict:
        """Convert Position to DynamoDB item format."""
        return {
            # Keys
            "trading_date": date_str,
            "ticker": position.ticker,
            # Core data
            "shares": Decimal(str(position.shares)),
            "avg_cost": Decimal(str(position.avg_cost)),
            "current_price": Decimal(str(position.current_price)),
            "total_invested": Decimal(str(position.total_invested)),
            "market_value": Decimal(str(position.market_value)),
            # Temporal tracking
            "last_holding_date": (
                position.last_holding_date.isoformat()
                if position.last_holding_date
                else None
            ),
            # P&L tracking
            "realized_gains": Decimal(str(position.realized_gains)),
            "realized_losses": Decimal(str(position.realized_losses)),
            "unrealized_gains": Decimal(str(position.unrealized_gains)),
            "unrealized_losses": Decimal(str(position.unrealized_losses)),
            "realized_gain_loss": Decimal(str(position.realized_gain_loss)),
            "unrealized_gain_loss": Decimal(str(position.unrealized_gain_loss)),
            # Performance metrics
            "daily_return": Decimal(str(position.daily_return)),
            "cumulative_return": Decimal(str(position.cumulative_return)),
            # Active weight analytics
            "position_weight": Decimal(str(position.position_weight)),
            "benchmark_weight": Decimal(str(position.benchmark_weight)),
            "active_weight": Decimal(str(position.active_weight)),
            "active_return_contribution": Decimal(
                str(position.active_return_contribution)
            ),
            "active_risk_contribution": Decimal(str(position.active_risk_contribution)),
            "is_overweight": position.is_overweight,
            "is_underweight": position.is_underweight,
            # Benchmark linking
            "synthetic_portfolio_id": position.synthetic_portfolio_id,
            # Metadata
            "created_at": datetime.now(UTC).isoformat(),
            "updated_at": datetime.now(UTC).isoformat(),
        }

    def _transaction_to_dynamodb_item(self, transaction: Transaction) -> dict:
        """Convert Transaction to DynamoDB item."""
        return {
            "user_id": transaction.user_id,
            "ticker_timestamp": f"{transaction.ticker}#{transaction.timestamp.isoformat()}",
            "id": transaction.id,
            "portfolio_id": transaction.portfolio_id,
            "ticker": transaction.ticker,
            "transaction_type": transaction.type.value,
            "shares": Decimal(str(transaction.shares)),
            "price": Decimal(str(transaction.price)),
            "timestamp": transaction.timestamp.isoformat(),
            "notes": transaction.notes or "",
            "created_at": datetime.now(UTC).isoformat(),
            "updated_at": datetime.now(UTC).isoformat(),
        }

    def _batch_items(self, items: list, batch_size: int) -> Iterator[list]:
        """Yield batches of items from a list."""
        for i in range(0, len(items), batch_size):
            yield items[i : i + batch_size]

    def _batch_items_generator(
        self, items_gen: Iterator, batch_size: int
    ) -> Iterator[list]:
        """Yield batches of items from a generator to save memory."""
        batch = []
        for item in items_gen:
            batch.append(item)
            if len(batch) >= batch_size:
                yield batch
                batch = []

        # Yield remaining items if any
        if batch:
            yield batch

    def _create_success_response(
        self,
        portfolio_id: str,
        user_id: str,
        metrics: ProcessingMetrics,
        date_range: tuple[str, str],
        end_date_override: str | None,
    ) -> dict:
        """Create success response with metrics."""
        start_date, end_date = date_range
        return {
            "status": "success",
            "portfolio_id": portfolio_id,
            "user_id": user_id,
            "processing_timestamp": datetime.now(UTC).isoformat(),
            "date_range": f"{start_date} to {end_date}",
            "end_date_source": "provided" if end_date_override else "auto_today",
            "metrics": metrics.to_dict(),
        }

    def _create_error_response(
        self, portfolio_id: str, user_id: str, error: str
    ) -> dict:
        """Create error response."""
        return {
            "status": "error",
            "error": error,
            "portfolio_id": portfolio_id,
            "user_id": user_id,
            "processing_timestamp": datetime.now(UTC).isoformat(),
        }

    def get_transactions(
        self,
        portfolio_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int = 0,
    ) -> dict:
        """
        Get transactions for a portfolio with pagination support.

        Args:
            portfolio_id: Portfolio identifier
            start_date: Optional start date filter (YYYY-MM-DD)
            end_date: Optional end date filter (YYYY-MM-DD)
            limit: Maximum number of transactions to return (0 = no limit)

        Returns:
            Dictionary with transactions and metadata
        """
        try:
            from boto3.dynamodb.conditions import Attr, Key

            # Build query conditions
            key_condition = Key("user_id").eq(
                portfolio_id
            )  # Assuming user_id maps to portfolio queries
            filter_conditions = []

            if start_date:
                filter_conditions.append(Attr("timestamp").gte(start_date))
            if end_date:
                filter_conditions.append(Attr("timestamp").lte(f"{end_date}T23:59:59"))

            # Combine filter conditions
            filter_expression = None
            if filter_conditions:
                filter_expression = filter_conditions[0]
                for condition in filter_conditions[1:]:
                    filter_expression = filter_expression & condition

            # Query transactions
            query_params = {"KeyConditionExpression": key_condition}
            if filter_expression:
                query_params["FilterExpression"] = filter_expression
            if limit > 0:
                query_params["Limit"] = limit

            response = self.transaction_table.query(**query_params)
            transactions = response.get("Items", [])

            # Convert Decimal types for JSON serialization
            for tx in transactions:
                for key, value in tx.items():
                    if hasattr(value, "to_eng_string"):  # Decimal type
                        tx[key] = float(value)

            return {
                "status": "success",
                "portfolio_id": portfolio_id,
                "transactions": transactions,
                "count": len(transactions),
                "date_range": f"{start_date or 'N/A'} to {end_date or 'N/A'}",
                "message": f"Retrieved {len(transactions)} transactions",
            }

        except Exception as e:
            self.logger.exception("Failed to get transactions: %s", e)
            return {
                "status": "error",
                "error": str(e),
                "portfolio_id": portfolio_id,
                "transactions": [],
                "count": 0,
            }

    def get_position_snapshots(
        self,
        portfolio_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
        ticker: str | None = None,
        limit: int = 0,
    ) -> dict:
        """
        Get position snapshots for a portfolio with pagination support.

        Args:
            portfolio_id: Portfolio identifier
            start_date: Optional start date filter (YYYY-MM-DD)
            end_date: Optional end date filter (YYYY-MM-DD)
            ticker: Optional ticker filter
            limit: Maximum number of snapshots to return (0 = no limit)

        Returns:
            Dictionary with snapshots and metadata
        """
        try:
            from boto3.dynamodb.conditions import Attr, Key

            # Use the portfolio-date-index GSI for efficient querying
            key_condition = Key("portfolio_id").eq(portfolio_id)

            # Add date range conditions
            if start_date and end_date:
                key_condition = key_condition & Key("trading_date").between(
                    start_date, end_date
                )
            elif start_date:
                key_condition = key_condition & Key("trading_date").gte(start_date)
            elif end_date:
                key_condition = key_condition & Key("trading_date").lte(end_date)

            # Build filter conditions
            filter_conditions = []
            if ticker:
                filter_conditions.append(Attr("ticker").eq(ticker))

            # Combine filter conditions
            filter_expression = None
            if filter_conditions:
                filter_expression = filter_conditions[0]
                for condition in filter_conditions[1:]:
                    filter_expression = filter_expression & condition

            # Query snapshots using GSI
            query_params = {
                "IndexName": self.config.PORTFOLIO_DATE_INDEX,
                "KeyConditionExpression": key_condition,
            }
            if filter_expression:
                query_params["FilterExpression"] = filter_expression
            if limit > 0:
                query_params["Limit"] = limit

            response = self.position_snapshot_table.query(**query_params)
            snapshots = response.get("Items", [])

            # Convert Decimal types for JSON serialization
            for snapshot in snapshots:
                for key, value in snapshot.items():
                    if hasattr(value, "to_eng_string"):  # Decimal type
                        snapshot[key] = float(value)

            # Group snapshots by date for easier consumption
            snapshots_by_date = {}
            for snapshot in snapshots:
                date = snapshot.get("trading_date")
                if date not in snapshots_by_date:
                    snapshots_by_date[date] = []
                snapshots_by_date[date].append(snapshot)

            return {
                "status": "success",
                "portfolio_id": portfolio_id,
                "snapshots": snapshots,
                "snapshots_by_date": snapshots_by_date,
                "count": len(snapshots),
                "date_count": len(snapshots_by_date),
                "date_range": f"{start_date or 'N/A'} to {end_date or 'N/A'}",
                "ticker_filter": ticker,
                "message": f"Retrieved {len(snapshots)} position snapshots",
            }

        except Exception as e:
            self.logger.exception("Failed to get position snapshots: %s", e)
            return {
                "status": "error",
                "error": str(e),
                "portfolio_id": portfolio_id,
                "snapshots": [],
                "snapshots_by_date": {},
                "count": 0,
            }


# Backwards compatibility alias
PositionPipelineService = PositionPipeline
