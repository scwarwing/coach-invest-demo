"""
Behavioral Attribution Service for Investment Sizing Decision Analysis.

This service analyzes sizing behavior and behavioral biases in investment decisions
by comparing realized vs unrealized gains/losses, active weight decisions against
benchmarks, win rates, and time-based performance metrics.

Focus: Sizing decisions only (not entry/exit timing)

Architecture:
- BehavioralAttributionService: Main orchestrator
- Specialized calculators for different metrics
- Repository pattern for data persistence
- Configuration management for constants
"""

import decimal
import hashlib
import logging
import os
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from statistics import mean
from typing import Any

import boto3
import pandas as pd
from boto3.dynamodb.conditions import Key
from pydantic import BaseModel, Field

# Import domain models
from backend.shared.domain.portfolio import Portfolio
from backend.shared.domain.synthetic_portfolio import SyntheticPortfolio

# Import DynamoDB utilities
from backend.shared.utils.dynamodb_utils import paginated_query

# Configure logging
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Add console handler if not already present
if not logger.handlers:
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)


@dataclass(frozen=True)
class BehavioralAttributionConfig:
    """Configuration for behavioral attribution analysis."""

    # Thresholds
    DISPOSITION_BIAS_THRESHOLD: float = 0.6
    POOR_WIN_RATE_THRESHOLD: float = 0.4
    POOR_ACTIVE_RETURN_THRESHOLD: float = -0.02

    # Scoring weights
    DISPOSITION_SKILL_WEIGHT: float = 0.4
    WIN_RATE_SKILL_WEIGHT: float = 0.4
    ACTIVE_WEIGHT_SKILL_WEIGHT: float = 0.2

    # Portfolio optimization parameters
    OPTIMAL_POSITION_COUNT: int = 12
    MIN_MEANINGFUL_POSITION_WEIGHT: float = 0.001

    # Active return normalization range
    ACTIVE_RETURN_MIN: float = -0.1
    ACTIVE_RETURN_MAX: float = 0.1

    # DynamoDB tables
    behavioral_attribution_table: str = os.environ.get(
        "BEHAVIORAL_ATTRIBUTION_TABLE", "llm-investing-coach-dev-behavioral-attribution"
    )
    portfolio_snapshots_table: str = os.environ.get(
        "PORTFOLIO_SNAPSHOTS_TABLE", "llm-investing-coach-dev-portfolio-snapshots"
    )
    position_snapshots_table: str = os.environ.get(
        "POSITION_SNAPSHOTS_TABLE", "llm-investing-coach-dev-position-snapshots"
    )


class PortfolioDataService:
    """Service for querying portfolio and position snapshots from DynamoDB."""

    def __init__(self, config: BehavioralAttributionConfig) -> None:
        self.dynamodb = boto3.resource("dynamodb")
        self.portfolio_table = self.dynamodb.Table(config.portfolio_snapshots_table)
        self.position_table = self.dynamodb.Table(config.position_snapshots_table)
        self.logger = logger

    def get_portfolio_snapshots(
        self,
        portfolio_id: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 0,  # 0 means no limit, get all data
    ) -> list[Portfolio]:
        """Query portfolio snapshots from DynamoDB with automatic pagination."""
        try:
            # Build query parameters using boto3 Key conditions
            key_condition = Key("portfolio_id").eq(portfolio_id)

            query_kwargs = {
                "KeyConditionExpression": key_condition,
                "ScanIndexForward": True,  # Oldest first for chronological order
            }

            # Add date range filter if specified
            if start_date and end_date:
                key_condition = key_condition & Key("trading_date").between(
                    start_date.isoformat(), end_date.isoformat()
                )
                query_kwargs["KeyConditionExpression"] = key_condition
            elif start_date:
                key_condition = key_condition & Key("trading_date").gte(
                    start_date.isoformat()
                )
                query_kwargs["KeyConditionExpression"] = key_condition
            elif end_date:
                key_condition = key_condition & Key("trading_date").lte(
                    end_date.isoformat()
                )
                query_kwargs["KeyConditionExpression"] = key_condition

            # Use paginated query to get all results
            items = paginated_query(self.portfolio_table, query_kwargs, limit)

            # Batch load all positions for the date range to avoid N+1 queries
            self.logger.info(
                "Batch loading positions for %s portfolio snapshots", len(items)
            )
            positions_by_date = self.get_position_snapshots_batch(
                portfolio_id, start_date, end_date
            )

            portfolios = []
            for item in items:
                # Convert DynamoDB item to Portfolio object
                portfolio = self._convert_dynamodb_item_to_portfolio(item)

                # Get positions for this date from the batch-loaded data
                date_str = datetime.fromisoformat(item["trading_date"]).strftime(
                    "%Y-%m-%d"
                )
                positions = positions_by_date.get(date_str, [])
                portfolio.positions = {pos.ticker: pos for pos in positions}

                portfolios.append(portfolio)

            self.logger.info(
                "Retrieved %s portfolio snapshots with positions for %s",
                len(portfolios),
                portfolio_id,
            )
            return portfolios

        except Exception as e:
            self.logger.exception("Failed to retrieve portfolio snapshots: %s", str(e))
            raise

    def get_portfolio_snapshots_streaming(
        self,
        portfolio_id: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 0,
        batch_size: int = 50,
    ) -> Generator[list[Portfolio], None, None]:
        """
        Stream portfolio snapshots in batches for memory-efficient processing.

        Yields batches of Portfolio objects instead of loading all into memory.
        """
        try:
            # Build query parameters using boto3 Key conditions
            key_condition = Key("portfolio_id").eq(portfolio_id)

            query_kwargs = {
                "KeyConditionExpression": key_condition,
                "ScanIndexForward": True,  # Oldest first for chronological order
            }

            # Add date range filter if specified
            if start_date and end_date:
                key_condition = key_condition & Key("trading_date").between(
                    start_date.isoformat(), end_date.isoformat()
                )
                query_kwargs["KeyConditionExpression"] = key_condition
            elif start_date:
                key_condition = key_condition & Key("trading_date").gte(
                    start_date.isoformat()
                )
                query_kwargs["KeyConditionExpression"] = key_condition
            elif end_date:
                key_condition = key_condition & Key("trading_date").lte(
                    end_date.isoformat()
                )
                query_kwargs["KeyConditionExpression"] = key_condition

            # Stream results in batches
            last_evaluated_key = None
            total_processed = 0

            while True:
                # Set batch size for this query
                current_batch_size = batch_size
                if limit > 0:
                    remaining = limit - total_processed
                    if remaining <= 0:
                        break
                    current_batch_size = min(batch_size, remaining)

                query_kwargs["Limit"] = current_batch_size

                if last_evaluated_key:
                    query_kwargs["ExclusiveStartKey"] = last_evaluated_key

                # Query this batch
                response = self.portfolio_table.query(**query_kwargs)
                items = response.get("Items", [])

                if not items:
                    break

                # Batch load positions for this batch of portfolios
                if items:
                    batch_start_date = min(
                        datetime.fromisoformat(item["trading_date"]) for item in items
                    )
                    batch_end_date = max(
                        datetime.fromisoformat(item["trading_date"]) for item in items
                    )

                    self.logger.debug(
                        "Batch loading positions for dates %s to %s",
                        batch_start_date.strftime("%Y-%m-%d"),
                        batch_end_date.strftime("%Y-%m-%d"),
                    )
                    positions_by_date = self.get_position_snapshots_batch(
                        portfolio_id, batch_start_date, batch_end_date
                    )

                # Convert items to Portfolio objects with positions
                batch_portfolios = []
                for item in items:
                    portfolio = self._convert_dynamodb_item_to_portfolio(item)

                    # Get positions for this date from the batch-loaded data
                    date_str = datetime.fromisoformat(item["trading_date"]).strftime(
                        "%Y-%m-%d"
                    )
                    positions = positions_by_date.get(date_str, [])
                    portfolio.positions = {pos.ticker: pos for pos in positions}

                    batch_portfolios.append(portfolio)

                total_processed += len(batch_portfolios)

                # Yield this batch
                if batch_portfolios:
                    yield batch_portfolios

                # Check if we have more data
                last_evaluated_key = response.get("LastEvaluatedKey")
                if not last_evaluated_key:
                    break

                self.logger.debug(
                    "Streamed batch of %s portfolios (total: %s)",
                    len(batch_portfolios),
                    total_processed,
                )

            self.logger.info(
                "Completed streaming %s portfolio snapshots for %s",
                total_processed,
                portfolio_id,
            )

        except Exception as e:
            self.logger.exception("Failed to stream portfolio snapshots: %s", str(e))
            raise

    def _get_position_snapshots_cached(
        self, portfolio_id: str, trading_date: datetime
    ) -> list["Position"]:
        """
        Optimized position loading with basic caching to avoid repeated queries.
        """
        # Simple cache key
        cache_key = f"{portfolio_id}#{trading_date.strftime('%Y-%m-%d')}"

        # Use a simple instance-level cache
        if not hasattr(self, "_position_cache"):
            self._position_cache = {}

        if cache_key in self._position_cache:
            return self._position_cache[cache_key]

        # Load positions
        positions = self.get_position_snapshots(portfolio_id, trading_date)

        # Cache the result (limit cache size to prevent memory issues)
        if len(self._position_cache) > 100:  # Simple LRU-like behavior
            # Remove oldest entries
            oldest_keys = list(self._position_cache.keys())[:50]
            for key in oldest_keys:
                del self._position_cache[key]

        self._position_cache[cache_key] = positions
        return positions

    def get_position_snapshots_batch(
        self,
        portfolio_id: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> dict[str, list["Position"]]:
        """
        Query position snapshots for a portfolio across a date range using GSI.
        Returns a dictionary mapping date strings to lists of positions.
        Much more efficient than individual queries per date.
        """
        try:
            # Build query parameters using boto3 Key conditions
            key_condition = Key("portfolio_id").eq(portfolio_id)

            query_kwargs = {
                "IndexName": "portfolio-date-index",  # Use the GSI
                "KeyConditionExpression": key_condition,
            }

            # Add date range filter if specified
            if start_date and end_date:
                start_date_str = start_date.strftime("%Y-%m-%d")
                end_date_str = end_date.strftime("%Y-%m-%d")
                key_condition = key_condition & Key("trading_date").between(
                    start_date_str, end_date_str
                )
                query_kwargs["KeyConditionExpression"] = key_condition
                self.logger.info(
                    "Querying positions for %s from %s to %s",
                    portfolio_id,
                    start_date_str,
                    end_date_str,
                )
            elif start_date:
                start_date_str = start_date.strftime("%Y-%m-%d")
                key_condition = key_condition & Key("trading_date").gte(start_date_str)
                query_kwargs["KeyConditionExpression"] = key_condition
                self.logger.info(
                    "Querying positions for %s from %s", portfolio_id, start_date_str
                )
            elif end_date:
                end_date_str = end_date.strftime("%Y-%m-%d")
                key_condition = key_condition & Key("trading_date").lte(end_date_str)
                query_kwargs["KeyConditionExpression"] = key_condition
                self.logger.info(
                    "Querying positions for %s up to %s", portfolio_id, end_date_str
                )
            else:
                self.logger.info("Querying all positions for %s", portfolio_id)

            # Use paginated query to get all positions
            items = paginated_query(
                self.position_table, query_kwargs, limit=0
            )  # No limit

            self.logger.info(
                "Found %s raw position items for %s", len(items), portfolio_id
            )

            # Group positions by date
            positions_by_date = {}
            conversion_errors = 0

            for item in items:
                try:
                    position = self._convert_dynamodb_item_to_position(item)
                    date_str = position.trading_date.strftime("%Y-%m-%d")

                    if date_str not in positions_by_date:
                        positions_by_date[date_str] = []

                    positions_by_date[date_str].append(position)

                except Exception as e:
                    conversion_errors += 1
                    self.logger.exception("Failed to convert position item: %s", str(e))
                    continue

            total_positions = sum(
                len(positions) for positions in positions_by_date.values()
            )
            self.logger.info(
                "Successfully converted %s position snapshots across %s dates for %s",
                total_positions,
                len(positions_by_date),
                portfolio_id,
            )

            if conversion_errors > 0:
                self.logger.warning(
                    "Failed to convert %s position items", conversion_errors
                )

            return positions_by_date

        except Exception as e:
            self.logger.exception(
                "Failed to retrieve position snapshots for %s: %s", portfolio_id, str(e)
            )
            return {}

    def get_position_snapshots(
        self, portfolio_id: str, trading_date: datetime
    ) -> list["Position"]:
        """Query position snapshots for a specific portfolio and date using GSI."""
        try:
            # Format date as YYYY-MM-DD (without time component)
            date_str = trading_date.strftime("%Y-%m-%d")

            # Use the portfolio-date-index GSI to query by portfolio_id and trading_date
            # GSI schema: portfolio_id (HASH) + trading_date (RANGE)
            key_condition = Key("portfolio_id").eq(portfolio_id) & Key(
                "trading_date"
            ).eq(date_str)

            query_kwargs = {
                "IndexName": "portfolio-date-index",  # Use the GSI
                "KeyConditionExpression": key_condition,
            }

            self.logger.debug("Querying positions for %s on %s", portfolio_id, date_str)

            # Use paginated query to get all positions for this date
            items = paginated_query(
                self.position_table, query_kwargs, limit=0
            )  # No limit

            self.logger.debug(
                "Found %s raw position items for %s on %s",
                len(items),
                portfolio_id,
                date_str,
            )

            positions = []
            for item in items:
                try:
                    position = self._convert_dynamodb_item_to_position(item)
                    positions.append(position)
                except Exception as e:
                    self.logger.exception("Failed to convert position item: %s", str(e))
                    continue

            self.logger.debug(
                "Successfully converted %s position snapshots for %s on %s",
                len(positions),
                portfolio_id,
                date_str,
            )
            return positions

        except Exception as e:
            self.logger.exception(
                "Failed to retrieve position snapshots for %s on %s: %s",
                portfolio_id,
                trading_date,
                str(e),
            )
            return []

    def _convert_dynamodb_item_to_portfolio(self, item: dict[str, Any]) -> Portfolio:
        """Convert DynamoDB item to Portfolio object."""
        # Convert Decimal to float
        item = self._convert_decimal_to_float(item)

        # Parse datetime
        item["trading_date"] = datetime.fromisoformat(item["trading_date"])

        # Create Portfolio object (positions will be loaded separately)
        return Portfolio(**item)

    def _convert_dynamodb_item_to_position(self, item: dict[str, Any]) -> "Position":
        """Convert DynamoDB item to Position object."""
        # Import here to avoid circular imports
        from backend.shared.domain.portfolio import Position

        # Convert Decimal to float
        item = self._convert_decimal_to_float(item)

        # Parse datetime
        item["trading_date"] = datetime.fromisoformat(item["trading_date"])
        if item.get("last_holding_date"):
            item["last_holding_date"] = datetime.fromisoformat(
                item["last_holding_date"]
            )

        # Create Position object
        return Position(**item)

    def _convert_decimal_to_float(self, obj: Any) -> Any:
        """Recursively convert Decimal to float."""
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, dict):
            return {k: self._convert_decimal_to_float(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._convert_decimal_to_float(item) for item in obj]
        return obj


class BehavioralAttributionRepository(ABC):
    """Abstract repository for behavioral attribution data persistence."""

    @abstractmethod
    def save_snapshot(self, snapshot: "BehavioralAttributionSnapshot") -> None:
        """Save a behavioral attribution snapshot."""

    @abstractmethod
    def get_snapshots(
        self,
        portfolio_id: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 100,
    ) -> list["BehavioralAttributionSnapshot"]:
        """Retrieve behavioral attribution snapshots."""


class DynamoDBBehavioralAttributionRepository(BehavioralAttributionRepository):
    """DynamoDB implementation of behavioral attribution repository."""

    def __init__(self, config: BehavioralAttributionConfig) -> None:
        self.dynamodb = boto3.resource("dynamodb")
        self.table = self.dynamodb.Table(config.behavioral_attribution_table)
        self.logger = logger

    def save_snapshot(self, snapshot: "BehavioralAttributionSnapshot") -> None:
        """Save snapshot to DynamoDB."""
        try:
            item = self._convert_snapshot_to_dynamodb_item(snapshot)
            self.table.put_item(Item=item)
            self.logger.debug(
                "Saved snapshot for %s on %s",
                snapshot.portfolio_id,
                snapshot.trading_date,
            )
        except Exception as e:
            self.logger.exception("Failed to save snapshot: %s", str(e))
            raise

    def get_snapshots(
        self,
        portfolio_id: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 0,  # 0 means no limit
    ) -> list["BehavioralAttributionSnapshot"]:
        """Retrieve snapshots from DynamoDB with automatic pagination."""
        try:
            # Build query parameters using boto3 Key conditions
            key_condition = Key("portfolio_id").eq(portfolio_id)

            query_kwargs = {
                "KeyConditionExpression": key_condition,
                "ScanIndexForward": False,  # Most recent first
            }

            # Add date range filter if specified (using analysis_date as sort key)
            if start_date and end_date:
                key_condition = key_condition & Key("analysis_date").between(
                    start_date.isoformat(), end_date.isoformat()
                )
                query_kwargs["KeyConditionExpression"] = key_condition
            elif start_date:
                key_condition = key_condition & Key("analysis_date").gte(
                    start_date.isoformat()
                )
                query_kwargs["KeyConditionExpression"] = key_condition
            elif end_date:
                key_condition = key_condition & Key("analysis_date").lte(
                    end_date.isoformat()
                )
                query_kwargs["KeyConditionExpression"] = key_condition

            # Use paginated query to get all results
            items = paginated_query(self.table, query_kwargs, limit)

            return [self._convert_dynamodb_item_to_snapshot(item) for item in items]

        except Exception as e:
            self.logger.exception("Failed to retrieve snapshots: %s", str(e))
            return []

    def _convert_snapshot_to_dynamodb_item(
        self, snapshot: "BehavioralAttributionSnapshot"
    ) -> dict[str, Any]:
        """Convert snapshot to DynamoDB item format."""
        item = {
            "portfolio_id": snapshot.portfolio_id,
            "analysis_date": snapshot.trading_date.isoformat(),  # Use analysis_date as the sort key
            "trading_date": snapshot.trading_date.isoformat(),  # Keep trading_date for reference
            "user_id": snapshot.user_id,
            "analysis_timestamp": snapshot.analysis_timestamp.isoformat(),
            "synthetic_portfolio_id": snapshot.synthetic_portfolio_id,
            "disposition_effect": snapshot.disposition_effect.dict(),
            # 'sizing_efficiency': snapshot.sizing_efficiency.dict(),
            "win_rate_analysis": snapshot.win_rate_analysis.dict(),
            "time_based_performance": snapshot.time_based_performance.dict(),
            "growth_score": Decimal(str(snapshot.growth_score)),
            "behavioral_skill_score": Decimal(str(snapshot.behavioral_skill_score)),
            "key_biases": snapshot.key_biases,
            # 'sizing_category': snapshot.sizing_category,
            "growth_trend": snapshot.growth_trend,
            "key_insights": snapshot.key_insights,
        }
        return self._convert_floats_to_decimal(item)

    def _convert_dynamodb_item_to_snapshot(
        self, item: dict[str, Any]
    ) -> "BehavioralAttributionSnapshot":
        """Convert DynamoDB item to snapshot."""
        item = self._convert_decimal_to_float(item)

        # Parse datetime fields
        # Use analysis_date if available, otherwise fall back to trading_date
        if "analysis_date" in item:
            item["trading_date"] = datetime.fromisoformat(item["analysis_date"])
        elif "trading_date" in item:
            item["trading_date"] = datetime.fromisoformat(item["trading_date"])

        item["analysis_timestamp"] = datetime.fromisoformat(item["analysis_timestamp"])

        # Ensure synthetic_portfolio_id field exists
        if "synthetic_portfolio_id" not in item:
            item["synthetic_portfolio_id"] = None

        # Create nested models
        item["disposition_effect"] = DispositionEffectMetrics(
            **item["disposition_effect"]
        )
        # item['sizing_efficiency'] = SizingEfficiencyMetrics(**item['sizing_efficiency'])
        item["win_rate_analysis"] = WinRateMetrics(**item["win_rate_analysis"])
        item["time_based_performance"] = TimeBasedPerformanceMetrics(
            **item["time_based_performance"]
        )

        return BehavioralAttributionSnapshot(**item)

    def _convert_floats_to_decimal(self, obj: Any) -> Any:
        """Recursively convert floats to Decimal for DynamoDB."""
        if isinstance(obj, float):
            # Handle special float values and very large numbers
            if obj != obj:  # NaN
                return Decimal(0)
            if obj == float("inf"):
                return Decimal(999999999)  # Large but finite number
            if obj == float("-inf"):
                return Decimal(-999999999)
            if abs(obj) > 1e20:  # Very large numbers that might cause overflow
                return Decimal(999999999) if obj > 0 else Decimal(-999999999)
            try:
                return Decimal(str(obj))
            except (decimal.Overflow, decimal.InvalidOperation):
                # Fallback for problematic numbers
                return Decimal(0)
        elif isinstance(obj, dict):
            return {k: self._convert_floats_to_decimal(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._convert_floats_to_decimal(item) for item in obj]
        else:
            return obj

    def _convert_decimal_to_float(self, obj: Any) -> Any:
        """Recursively convert Decimal to float."""
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, dict):
            return {k: self._convert_decimal_to_float(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._convert_decimal_to_float(item) for item in obj]
        return obj


class DispositionEffectMetrics(BaseModel):
    """Metrics for disposition effect analysis."""

    realized_gains: float = Field(default=0.0, description="Total realized gains")
    realized_losses: float = Field(default=0.0, description="Total realized losses")
    unrealized_gains: float = Field(default=0.0, description="Total unrealized gains")
    unrealized_losses: float = Field(default=0.0, description="Total unrealized losses")
    winner_positions_held: int = Field(
        default=0, description="Number of winning positions held"
    )
    loser_positions_held: int = Field(
        default=0, description="Number of losing positions held"
    )
    winner_sell_rate: float = Field(
        default=0.0, description="Rate of selling winning positions"
    )
    loser_sell_rate: float = Field(
        default=0.0, description="Rate of selling losing positions"
    )
    disposition_ratio: float = Field(
        default=0.0, description="Disposition effect ratio (higher = more bias)"
    )
    disposition_bias_score: float = Field(
        default=0.5, description="Normalized bias score (0-1, lower is better)"
    )


# class SizingEfficiencyMetrics(BaseModel):
#     """Metrics for sizing efficiency and diversification."""
#     total_positions: int = Field(default=0, description="Number of positions")
#     avg_position_size: float = Field(default=0.0, description="Average position weight")
#     median_position_size: float = Field(default=0.0, description="Median position weight")
#     max_position_size: float = Field(default=0.0, description="Largest position weight")
#     min_position_size: float = Field(default=0.0, description="Smallest position weight")
#     herfindahl_index: float = Field(default=0.0, description="Concentration index (lower is better)")
#     concentration_ratio_top5: float = Field(default=0.0, description="Top 5 positions concentration")
#     diversification_score: float = Field(default=0.0, description="Diversification score (0-1, higher is better)")
#     sizing_efficiency_score: float = Field(default=0.0, description="Overall sizing efficiency (0-1)")
#     position_size_volatility: float = Field(default=0.0, description="Volatility of position sizes")


class WinRateMetrics(BaseModel):
    """Metrics for position win rate analysis."""

    total_positions_analyzed: int = Field(
        default=0, description="Total positions in analysis"
    )
    winning_positions: int = Field(default=0, description="Number of winning positions")
    losing_positions: int = Field(default=0, description="Number of losing positions")
    overall_win_rate: float = Field(default=0.0, description="Overall win rate (0-1)")
    avg_winner_return: float = Field(
        default=0.0, description="Average return of winning positions"
    )
    avg_loser_return: float = Field(
        default=0.0, description="Average return of losing positions"
    )
    win_loss_ratio: float = Field(
        default=0.0, description="Ratio of avg winner to avg loser"
    )


class TimeBasedPerformanceMetrics(BaseModel):
    """Metrics for time-based performance analysis by position."""

    buy_30d_avg_price_return: float = Field(
        default=0.0,
        description="Average price return in 30 days after Buy transactions",
    )
    buy_60d_avg_price_return: float = Field(
        default=0.0,
        description="Average price return in 60 days after Buy transactions",
    )
    buy_90d_avg_price_return: float = Field(
        default=0.0,
        description="Average price return in 90 days after Buy transactions",
    )
    sell_30d_avg_price_return: float = Field(
        default=0.0,
        description="Average price return in 30 days after Sell transactions",
    )
    sell_60d_avg_price_return: float = Field(
        default=0.0,
        description="Average price return in 60 days after Sell transactions",
    )
    sell_90d_avg_price_return: float = Field(
        default=0.0,
        description="Average price return in 90 days after Sell transactions",
    )


class BehavioralAttributionSnapshot(BaseModel):
    """
    Complete behavioral attribution snapshot for a specific trading date.
    This is the schema for data stored in DynamoDB.
    """

    # Primary keys
    portfolio_id: str = Field(description="Portfolio identifier")
    trading_date: datetime = Field(description="Trading date for this snapshot")
    user_id: str = Field(description="User identifier")

    # Analysis metadata
    analysis_timestamp: datetime = Field(
        default_factory=datetime.now, description="When analysis was performed"
    )
    synthetic_portfolio_id: str | None = Field(
        default=None, description="Synthetic portfolio used for benchmark"
    )

    # Core behavioral metrics
    disposition_effect: DispositionEffectMetrics = Field(
        default_factory=DispositionEffectMetrics
    )
    # sizing_efficiency: SizingEfficiencyMetrics = Field(default_factory=SizingEfficiencyMetrics)
    win_rate_analysis: WinRateMetrics = Field(default_factory=WinRateMetrics)
    time_based_performance: TimeBasedPerformanceMetrics = Field(
        default_factory=TimeBasedPerformanceMetrics
    )

    # Growth and trend indicators
    growth_score: float = Field(
        default=0.0, description="Overall growth score vs previous period"
    )
    behavioral_skill_score: float = Field(
        default=0.5, description="Overall behavioral skill (0-1)"
    )
    key_biases: list[str] = Field(
        default_factory=list, description="Identified behavioral biases"
    )

    # Summary insights
    # sizing_category: str = Field(default="unknown", description="Sizing skill category")
    growth_trend: str = Field(default="stable", description="Growth trend category")
    key_insights: list[str] = Field(
        default_factory=list, description="Key insights for this period"
    )


class DispositionEffectCalculator:
    """Calculator for disposition effect metrics."""

    @staticmethod
    def calculate(
        previous_portfolio: Portfolio, current_portfolio: Portfolio
    ) -> DispositionEffectMetrics:
        """Calculate disposition effect metrics between two portfolio snapshots."""

        # Initialize counters
        realized_gains = 0.0
        realized_losses = 0.0
        unrealized_gains = 0.0
        unrealized_losses = 0.0
        winner_positions_held = 0
        loser_positions_held = 0

        # Get positions that were sold (in previous but not in current)
        prev_tickers = set(previous_portfolio.positions.keys())
        curr_tickers = set(current_portfolio.positions.keys())
        sold_tickers = prev_tickers - curr_tickers

        # Analyze sold positions for realized gains/losses
        for ticker in sold_tickers:
            prev_position = previous_portfolio.positions[ticker]
            gain_loss = prev_position.market_value - prev_position.total_invested

            if gain_loss > 0:
                realized_gains += gain_loss
            else:
                realized_losses += abs(gain_loss)

        # Analyze held positions for unrealized gains/losses
        for ticker in curr_tickers:
            if ticker in prev_tickers:  # Continuing position
                curr_position = current_portfolio.positions[ticker]
                gain_loss = curr_position.market_value - curr_position.total_invested

                if gain_loss > 0:
                    unrealized_gains += gain_loss
                    winner_positions_held += 1
                else:
                    unrealized_losses += abs(gain_loss)
                    loser_positions_held += 1

        # Calculate disposition effect ratios
        total_winners = (
            len(
                [
                    t
                    for t in sold_tickers
                    if previous_portfolio.positions[t].market_value
                    > previous_portfolio.positions[t].total_invested
                ]
            )
            + winner_positions_held
        )
        total_losers = (
            len(
                [
                    t
                    for t in sold_tickers
                    if previous_portfolio.positions[t].market_value
                    <= previous_portfolio.positions[t].total_invested
                ]
            )
            + loser_positions_held
        )

        sold_winners = len(
            [
                t
                for t in sold_tickers
                if previous_portfolio.positions[t].market_value
                > previous_portfolio.positions[t].total_invested
            ]
        )
        sold_losers = len(
            [
                t
                for t in sold_tickers
                if previous_portfolio.positions[t].market_value
                <= previous_portfolio.positions[t].total_invested
            ]
        )

        winner_sell_rate = sold_winners / total_winners if total_winners > 0 else 0
        loser_sell_rate = sold_losers / total_losers if total_losers > 0 else 0

        disposition_ratio = (
            winner_sell_rate / loser_sell_rate if loser_sell_rate > 0 else 0
        )
        disposition_bias_score = (
            min(disposition_ratio, 2.0) / 2.0
        )  # Normalized 0-1, lower is better

        return DispositionEffectMetrics(
            realized_gains=realized_gains,
            realized_losses=realized_losses,
            unrealized_gains=unrealized_gains,
            unrealized_losses=unrealized_losses,
            winner_positions_held=winner_positions_held,
            loser_positions_held=loser_positions_held,
            winner_sell_rate=winner_sell_rate,
            loser_sell_rate=loser_sell_rate,
            disposition_ratio=disposition_ratio,
            disposition_bias_score=disposition_bias_score,
        )


# COMMENTED OUT: SizingEfficiencyCalculator - position weight calculation not ready
# class SizingEfficiencyCalculator:
#     """Calculator for sizing efficiency metrics."""
#
#     @staticmethod
#     def calculate(
#         current_portfolio: Portfolio,
#         config: BehavioralAttributionConfig
#     ) -> SizingEfficiencyMetrics:
#         """Calculate sizing efficiency metrics for a portfolio."""
#
#         positions = current_portfolio.positions
#         total_value = current_portfolio.total_market_value
#
#         if not positions or total_value <= 0:
#             return SizingEfficiencyMetrics()
#
#         # Basic sizing metrics
#         position_weights = [pos.market_value / total_value for pos in positions.values()]
#         position_count = len([w for w in position_weights if w > config.MIN_MEANINGFUL_POSITION_WEIGHT])
#
#         # Concentration metrics
#         herfindahl_index = sum(w**2 for w in position_weights)
#         max_position_weight = max(position_weights) if position_weights else 0
#         min_position_weight = min([w for w in position_weights if w > 0]) if position_weights else 0
#         top_5_concentration = sum(sorted(position_weights, reverse=True)[:5])
#
#         # Position size volatility
#         position_size_volatility = stdev(position_weights) if len(position_weights) > 1 else 0
#
#         # Calculate sizing efficiency score
#         diversification_score = 1 - herfindahl_index
#         sizing_efficiency_score = SizingEfficiencyCalculator._calculate_overall_efficiency(
#             position_weights, diversification_score, position_count, config
#         )
#
#         return SizingEfficiencyMetrics(
#             total_positions=position_count,
#             avg_position_size=mean(position_weights) if position_weights else 0,
#             median_position_size=float(np.median(position_weights)) if position_weights else 0,
#             max_position_size=max_position_weight,
#             min_position_size=min_position_weight,
#             herfindahl_index=herfindahl_index,
#             concentration_ratio_top5=top_5_concentration,
#             diversification_score=diversification_score,
#             sizing_efficiency_score=sizing_efficiency_score,
#             position_size_volatility=position_size_volatility
#         )
#
#     @staticmethod
#     def _calculate_overall_efficiency(
#         position_weights: List[float],
#         diversification_score: float,
#         position_count: int,
#         config: BehavioralAttributionConfig
#     ) -> float:
#         """Calculate overall sizing efficiency score."""
#
#         if not position_weights:
#             return 0.0
#
#         # Diversification factor
#         diversification_factor = diversification_score
#
#         # Position count factor (optimal range around OPTIMAL_POSITION_COUNT)
#         position_factor = 1 - abs(position_count - config.OPTIMAL_POSITION_COUNT) / config.OPTIMAL_POSITION_COUNT
#         position_factor = max(0, min(1, position_factor))
#
#         # Position size consistency
#         size_volatility = stdev(position_weights) if len(position_weights) > 1 else 0
#         consistency_factor = max(0, 1 - size_volatility * 2)
#
#         # Weighted combination
#         efficiency_score = (
#             diversification_factor * 0.5 +
#             position_factor * 0.3 +
#             consistency_factor * 0.2
#         )
#
#         return max(0.0, min(1.0, efficiency_score))


# class SizingEfficiencyCalculator:
#     """Placeholder calculator for sizing efficiency metrics - DISABLED."""

#     @staticmethod
#     def calculate(
#         current_portfolio: Portfolio,
#         config: BehavioralAttributionConfig
#     ) -> SizingEfficiencyMetrics:
#         """Return empty metrics - sizing efficiency disabled until position weights are fixed."""
#         return SizingEfficiencyMetrics()


class WinRateCalculator:
    """Calculator for win rate metrics based on cumulative returns across all position snapshots."""

    def __init__(self, behavioral_service=None) -> None:
        """Initialize with reference to behavioral service for position data access."""
        self.behavioral_service = behavioral_service

    def calculate(
        self, previous_portfolio: Portfolio, current_portfolio: Portfolio
    ) -> WinRateMetrics:
        """
        Calculate win rate metrics by analyzing cumulative returns across all position snapshots.

        This method:
        1. Gets all position snapshots from min to max trading date
        2. For each date, analyzes position cumulative returns
        3. Calculates overall win rate and average returns

        NO FALLBACKS - if data is missing, the calculation fails.
        """

        if not self.behavioral_service:
            msg = "WinRateCalculator requires behavioral_service for historical position data access"
            raise ValueError(msg)

        # Get date range for analysis
        min(previous_portfolio.trading_date, current_portfolio.trading_date)
        max(previous_portfolio.trading_date, current_portfolio.trading_date)

        # Get positions from the current portfolio snapshot only
        # Win rate should be calculated from the current positions, not historical data
        all_cumulative_returns = []

        if current_portfolio.positions:
            for position in current_portfolio.positions.values():
                if position.shares > 0:  # Only positions with shares
                    cumulative_return = getattr(position, "cumulative_return", 0)
                    all_cumulative_returns.append(cumulative_return)

        if not all_cumulative_returns:
            msg = "No valid position records found with shares > 0"
            raise ValueError(msg)

        total_positions = len(all_cumulative_returns)
        winning_positions = len([r for r in all_cumulative_returns if r > 0])
        winner_returns = [r for r in all_cumulative_returns if r > 0]
        loser_returns = [r for r in all_cumulative_returns if r <= 0]

        if total_positions == 0:
            msg = "No valid positions found for win rate calculation"
            raise ValueError(msg)

        overall_win_rate = winning_positions / total_positions
        avg_winner_return = mean(winner_returns) if winner_returns else 0
        avg_loser_return = mean(loser_returns) if loser_returns else 0
        win_loss_ratio = (
            abs(avg_winner_return / avg_loser_return) if avg_loser_return != 0 else 0
        )

        return WinRateMetrics(
            total_positions_analyzed=total_positions,
            winning_positions=winning_positions,
            losing_positions=total_positions - winning_positions,
            overall_win_rate=overall_win_rate,
            avg_winner_return=avg_winner_return,
            avg_loser_return=avg_loser_return,
            win_loss_ratio=win_loss_ratio,
        )


class TimeBasedPerformanceCalculator:
    """Calculator for time-based performance metrics based on transaction analysis."""

    def __init__(
        self, config: BehavioralAttributionConfig, enable_threading: bool = True
    ) -> None:
        self.config = config
        self.enable_threading = enable_threading
        self.dynamodb = boto3.resource("dynamodb")
        self.transaction_table = self.dynamodb.Table(
            "llm-investing-coach-dev-transaction"
        )
        self.market_data_table = self.dynamodb.Table(
            "llm-investing-coach-dev-market-data"
        )
        self.logger = logger

        # Caches for frequently accessed data
        self._transaction_cache = {}
        self._market_data_cache = {}
        self._cache_ttl = 300  # 5 minutes cache TTL
        self._cache_lock = threading.Lock()

    def _get_cache_key(self, *args) -> str:
        """Generate a cache key from arguments."""
        key_string = "|".join(str(arg) for arg in args)
        return hashlib.md5(key_string.encode()).hexdigest()

    def _is_cache_valid(self, cache_entry: dict) -> bool:
        """Check if cache entry is still valid."""
        return time.time() - cache_entry.get("timestamp", 0) < self._cache_ttl

    def _get_cached_transactions(
        self, portfolio_id: str, user_id: str, end_date: datetime
    ) -> list[dict] | None:
        """Get cached transaction data if available and valid."""
        cache_key = self._get_cache_key(
            "transactions", portfolio_id, user_id, end_date.isoformat()
        )

        with self._cache_lock:
            if cache_key in self._transaction_cache:
                cache_entry = self._transaction_cache[cache_key]
                if self._is_cache_valid(cache_entry):
                    self.logger.debug(
                        "Using cached transactions for portfolio %s", portfolio_id
                    )
                    return cache_entry["data"]
                # Remove expired cache entry
                del self._transaction_cache[cache_key]
        return None

    def _cache_transactions(
        self, portfolio_id: str, user_id: str, end_date: datetime, data: list[dict]
    ) -> None:
        """Cache transaction data."""
        cache_key = self._get_cache_key(
            "transactions", portfolio_id, user_id, end_date.isoformat()
        )

        with self._cache_lock:
            self._transaction_cache[cache_key] = {
                "data": data,
                "timestamp": time.time(),
            }

    def _get_cached_market_data(
        self, ticker: str, start_date: datetime, end_date: datetime
    ) -> list[dict] | None:
        """Get cached market data if available and valid."""
        cache_key = self._get_cache_key(
            "market_data", ticker, start_date.isoformat(), end_date.isoformat()
        )

        with self._cache_lock:
            if cache_key in self._market_data_cache:
                cache_entry = self._market_data_cache[cache_key]
                if self._is_cache_valid(cache_entry):
                    self.logger.debug("Using cached market data for %s", ticker)
                    return cache_entry["data"]
                # Remove expired cache entry
                del self._market_data_cache[cache_key]
        return None

    def _cache_market_data(
        self, ticker: str, start_date: datetime, end_date: datetime, data: list[dict]
    ) -> None:
        """Cache market data."""
        cache_key = self._get_cache_key(
            "market_data", ticker, start_date.isoformat(), end_date.isoformat()
        )

        with self._cache_lock:
            self._market_data_cache[cache_key] = {
                "data": data,
                "timestamp": time.time(),
            }

    def calculate(
        self, portfolio_id: str, user_id: str, trading_date: datetime
    ) -> TimeBasedPerformanceMetrics:
        """
        Calculate time-based performance metrics using pandas for efficient vectorized operations.

        Args:
            portfolio_id: Portfolio identifier
            trading_date: Current trading date for analysis

        Returns:
            TimeBasedPerformanceMetrics with forward-looking performance analysis
        """
        try:
            start_time = time.time()

            # Get all transactions for this portfolio up to the trading date
            transactions = self._get_portfolio_transactions(
                portfolio_id, user_id, trading_date
            )

            if not transactions:
                return TimeBasedPerformanceMetrics()

            # Use pandas for efficient calculation
            result = self._calculate_performance_with_pandas(transactions, trading_date)

            calculation_time = time.time() - start_time
            self.logger.info(
                "Pandas-based performance calculation completed in %s seconds",
                calculation_time,
            )

            return result

        except Exception as e:
            self.logger.exception(
                "Failed to calculate time-based performance: %s", str(e)
            )
            return TimeBasedPerformanceMetrics()

    def _calculate_performance_with_pandas(
        self, transactions: list[dict], trading_date: datetime
    ) -> TimeBasedPerformanceMetrics:
        """
        Calculate time-based performance using pandas DataFrames for efficient vectorized operations.

        This approach:
        1. Converts transactions to DataFrame
        2. Gets all unique tickers and date ranges needed
        3. Bulk loads market data for all tickers
        4. Uses pandas merge and shift operations for efficient calculation
        """
        try:
            # Convert transactions to DataFrame
            df_transactions = pd.DataFrame(transactions)

            # Filter to stock transactions only
            stock_mask = df_transactions["transaction_type"].str.lower().isin(
                ["buy", "sell"]
            ) & ~df_transactions["ticker"].str.upper().isin(["#CASH_IN", "#CASH_OUT"])
            df_stock_txns = df_transactions[stock_mask].copy()

            if df_stock_txns.empty:
                return TimeBasedPerformanceMetrics()

            # Parse transaction dates and prices
            df_stock_txns["transaction_date"] = pd.to_datetime(
                df_stock_txns["timestamp"]
            ).dt.date
            df_stock_txns["price"] = df_stock_txns["price"].astype(float)

            # Get unique tickers and date range
            unique_tickers = df_stock_txns["ticker"].unique()
            min_date = df_stock_txns["transaction_date"].min()
            max_transaction_date = df_stock_txns["transaction_date"].max()
            max_date = (
                max_transaction_date + timedelta(days=140)
            )  # Ensure we have enough data for 90-day lookups from the latest transaction

            self.logger.info(
                "Processing %s transactions across %s tickers from %s to %s",
                len(df_stock_txns),
                len(unique_tickers),
                min_date,
                max_date,
            )

            # Bulk load market data for all tickers
            df_market = self._bulk_load_market_data(unique_tickers, min_date, max_date)

            if df_market.empty:
                self.logger.warning("No market data found for any tickers")
                return TimeBasedPerformanceMetrics()

            # Calculate forward-looking returns using pandas operations
            return self._calculate_forward_returns_vectorized(df_stock_txns, df_market)

        except Exception as e:
            self.logger.exception(
                "Error in pandas-based performance calculation: %s", str(e)
            )
            return TimeBasedPerformanceMetrics()

    def _bulk_load_market_data(
        self, tickers: list[str], start_date: datetime, end_date: datetime
    ) -> pd.DataFrame:
        """
        Bulk load market data for multiple tickers efficiently.
        """
        try:
            all_market_data = []

            for ticker in tickers:
                # Check cache first
                cached_data = self._get_cached_market_data(ticker, start_date, end_date)

                if cached_data is None:
                    # Query DynamoDB for this ticker
                    start_date_str = start_date.strftime("%Y-%m-%d")
                    end_date_str = end_date.strftime("%Y-%m-%d")

                    response = self.market_data_table.query(
                        KeyConditionExpression=Key("ticker").eq(ticker)
                        & Key("trading_date").between(start_date_str, end_date_str),
                        FilterExpression=Key("data_type").eq("historical"),
                        ScanIndexForward=True,
                    )

                    ticker_data = response.get("Items", [])

                    # Handle pagination
                    while "LastEvaluatedKey" in response:
                        response = self.market_data_table.query(
                            KeyConditionExpression=Key("ticker").eq(ticker)
                            & Key("trading_date").between(start_date_str, end_date_str),
                            FilterExpression=Key("data_type").eq("historical"),
                            ScanIndexForward=True,
                            ExclusiveStartKey=response["LastEvaluatedKey"],
                        )
                        ticker_data.extend(response.get("Items", []))

                    # Cache the results
                    self._cache_market_data(ticker, start_date, end_date, ticker_data)
                else:
                    ticker_data = cached_data

                all_market_data.extend(ticker_data)

            if not all_market_data:
                return pd.DataFrame()

            # Convert to DataFrame
            df_market = pd.DataFrame(all_market_data)

            # Clean and prepare data
            df_market["trading_date"] = pd.to_datetime(
                df_market["trading_date"]
            ).dt.date
            df_market["close_price"] = df_market["close_price"].astype(float)

            # Sort by ticker and date for efficient operations
            df_market = df_market.sort_values(["ticker", "trading_date"]).reset_index(
                drop=True
            )

            self.logger.info(
                "Loaded %s market data points for %s tickers",
                len(df_market),
                len(tickers),
            )

            return df_market[["ticker", "trading_date", "close_price"]]

        except Exception as e:
            self.logger.exception("Error bulk loading market data: %s", str(e))
            return pd.DataFrame()

    def _calculate_forward_returns_vectorized(
        self, df_transactions: pd.DataFrame, df_market: pd.DataFrame
    ) -> TimeBasedPerformanceMetrics:
        """
        Calculate forward-looking returns using vectorized pandas operations.

        This is the core optimization - instead of individual queries, we:
        1. Merge transactions with market data
        2. Use pandas shift operations to get future prices
        3. Calculate returns vectorized across all transactions
        """
        try:
            results = []

            # Group by ticker for efficient processing
            for ticker, ticker_txns in df_transactions.groupby("ticker"):
                # Get market data for this ticker
                ticker_market = df_market[df_market["ticker"] == ticker].copy()

                if ticker_market.empty:
                    self.logger.warning("No market data found for ticker %s", ticker)
                    continue

                # Sort market data by date
                ticker_market = ticker_market.sort_values("trading_date").reset_index(
                    drop=True
                )

                # Create a complete date index for proper shifting
                ticker_market = ticker_market.set_index("trading_date")

                # For each transaction, find forward-looking prices
                for _, txn in ticker_txns.iterrows():
                    txn_date = txn["transaction_date"]
                    txn_price = txn["price"]
                    txn_type = txn["transaction_type"].lower()

                    # Find the position of transaction date in market data
                    try:
                        if txn_date not in ticker_market.index:
                            # Find the next available date
                            future_dates = ticker_market.index[
                                ticker_market.index > txn_date
                            ]
                            if len(future_dates) == 0:
                                continue
                            start_idx = ticker_market.index.get_loc(future_dates[0])
                        else:
                            start_idx = ticker_market.index.get_loc(txn_date)

                        # Get forward prices (30, 60, 90 trading days)
                        forward_30d = None
                        forward_60d = None
                        forward_90d = None

                        if start_idx + 30 < len(ticker_market):
                            forward_30d = ticker_market.iloc[start_idx + 30][
                                "close_price"
                            ]

                        if start_idx + 60 < len(ticker_market):
                            forward_60d = ticker_market.iloc[start_idx + 60][
                                "close_price"
                            ]

                        if start_idx + 90 < len(ticker_market):
                            forward_90d = ticker_market.iloc[start_idx + 90][
                                "close_price"
                            ]

                        # Calculate returns
                        returns_30d = (
                            (forward_30d - txn_price) / txn_price
                            if forward_30d and txn_price > 0
                            else None
                        )
                        returns_60d = (
                            (forward_60d - txn_price) / txn_price
                            if forward_60d and txn_price > 0
                            else None
                        )
                        returns_90d = (
                            (forward_90d - txn_price) / txn_price
                            if forward_90d and txn_price > 0
                            else None
                        )

                        results.append(
                            {
                                "ticker": ticker,
                                "transaction_type": txn_type,
                                "transaction_date": txn_date,
                                "transaction_price": txn_price,
                                "forward_30d_return": returns_30d,
                                "forward_60d_return": returns_60d,
                                "forward_90d_return": returns_90d,
                            }
                        )

                    except Exception as e:
                        self.logger.warning(
                            "Error processing transaction for %s on %s: %s",
                            ticker,
                            txn_date,
                            str(e),
                        )
                        continue

            if not results:
                return TimeBasedPerformanceMetrics()

            # Convert results to DataFrame for efficient aggregation
            df_results = pd.DataFrame(results)

            # Calculate averages by transaction type
            buy_results = df_results[df_results["transaction_type"] == "buy"]
            sell_results = df_results[df_results["transaction_type"] == "sell"]

            # Calculate means, ignoring None values
            buy_30d_avg = (
                buy_results["forward_30d_return"].dropna().mean()
                if not buy_results.empty
                else 0.0
            )
            buy_60d_avg = (
                buy_results["forward_60d_return"].dropna().mean()
                if not buy_results.empty
                else 0.0
            )
            buy_90d_avg = (
                buy_results["forward_90d_return"].dropna().mean()
                if not buy_results.empty
                else 0.0
            )

            sell_30d_avg = (
                sell_results["forward_30d_return"].dropna().mean()
                if not sell_results.empty
                else 0.0
            )
            sell_60d_avg = (
                sell_results["forward_60d_return"].dropna().mean()
                if not sell_results.empty
                else 0.0
            )
            sell_90d_avg = (
                sell_results["forward_90d_return"].dropna().mean()
                if not sell_results.empty
                else 0.0
            )

            # Handle NaN values (convert to 0.0)
            buy_30d_avg = 0.0 if pd.isna(buy_30d_avg) else buy_30d_avg
            buy_60d_avg = 0.0 if pd.isna(buy_60d_avg) else buy_60d_avg
            buy_90d_avg = 0.0 if pd.isna(buy_90d_avg) else buy_90d_avg
            sell_30d_avg = 0.0 if pd.isna(sell_30d_avg) else sell_30d_avg
            sell_60d_avg = 0.0 if pd.isna(sell_60d_avg) else sell_60d_avg
            sell_90d_avg = 0.0 if pd.isna(sell_90d_avg) else sell_90d_avg

            self.logger.info("Calculated returns for %s transactions:", len(df_results))
            self.logger.info(
                "  Buy: 30d=%s, 60d=%s, 90d=%s", buy_30d_avg, buy_60d_avg, buy_90d_avg
            )
            self.logger.info(
                "  Sell: 30d=%s, 60d=%s, 90d=%s",
                sell_30d_avg,
                sell_60d_avg,
                sell_90d_avg,
            )

            return TimeBasedPerformanceMetrics(
                buy_30d_avg_price_return=buy_30d_avg,
                buy_60d_avg_price_return=buy_60d_avg,
                buy_90d_avg_price_return=buy_90d_avg,
                sell_30d_avg_price_return=sell_30d_avg,
                sell_60d_avg_price_return=sell_60d_avg,
                sell_90d_avg_price_return=sell_90d_avg,
            )

        except Exception as e:
            self.logger.exception("Error in vectorized return calculation: %s", str(e))
            return TimeBasedPerformanceMetrics()

    def _get_portfolio_transactions(
        self, portfolio_id: str, user_id: str, end_date: datetime
    ) -> list[dict]:
        """Get all transactions for a portfolio up to the specified date with caching."""
        # Check cache first
        cached_transactions = self._get_cached_transactions(
            portfolio_id, user_id, end_date
        )
        if cached_transactions is not None:
            return cached_transactions

        try:
            # Use the PortfolioTimeIndex GSI to query by portfolio_id
            response = self.transaction_table.query(
                IndexName="PortfolioTimeIndex",
                KeyConditionExpression=Key("portfolio_id").eq(portfolio_id),
            )

            all_transactions = response.get("Items", [])

            # Handle pagination
            while "LastEvaluatedKey" in response:
                response = self.transaction_table.query(
                    IndexName="PortfolioTimeIndex",
                    KeyConditionExpression=Key("portfolio_id").eq(portfolio_id),
                    ExclusiveStartKey=response["LastEvaluatedKey"],
                )
                all_transactions.extend(response.get("Items", []))

            # Filter transactions by end_date in memory using generator for memory efficiency
            end_date_iso = end_date.isoformat()
            filtered_transactions = [
                tx for tx in all_transactions if tx.get("timestamp", "") <= end_date_iso
            ]

            # Cache the results
            self._cache_transactions(
                portfolio_id, user_id, end_date, filtered_transactions
            )

            self.logger.info(
                "Retrieved %s transactions (out of %s total) for portfolio %s up to %s",
                len(filtered_transactions),
                len(all_transactions),
                portfolio_id,
                end_date_iso,
            )
            return filtered_transactions

        except Exception as e:
            self.logger.exception("Failed to retrieve transactions: %s", str(e))
            return []

    def _calculate_forward_performance(
        self, transactions: list[dict], transaction_type: str
    ) -> list[dict]:
        """
        Calculate forward-looking performance for transactions with optional threading.

        For each transaction, get the closing prices at 30, 60, 90 trading days forward
        and calculate the price change against the transaction price.
        """
        if not transactions:
            return []

        if self.enable_threading and len(transactions) > 5:
            return self._calculate_forward_performance_threaded(
                transactions, transaction_type
            )
        return self._calculate_forward_performance_sequential(
            transactions, transaction_type
        )

    def _calculate_forward_performance_sequential(
        self, transactions: list[dict], transaction_type: str
    ) -> list[dict]:
        """Sequential calculation of forward performance."""
        performances = []

        for tx in transactions:
            performance = self._process_single_transaction(tx, transaction_type)
            if performance:
                performances.append(performance)

        return performances

    def _calculate_forward_performance_threaded(
        self, transactions: list[dict], transaction_type: str
    ) -> list[dict]:
        """Threaded calculation of forward performance."""
        performances = []
        max_workers = min(len(transactions), 10)  # Limit concurrent threads

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all transactions for processing
            future_to_tx = {
                executor.submit(
                    self._process_single_transaction, tx, transaction_type
                ): tx
                for tx in transactions
            }

            # Collect results as they complete
            for future in as_completed(future_to_tx):
                try:
                    performance = future.result()
                    if performance:
                        performances.append(performance)
                except Exception as e:
                    tx = future_to_tx[future]
                    self.logger.exception(
                        "Failed to process transaction %s: %s",
                        tx.get("ticker", "unknown"),
                        str(e),
                    )

        return performances

    def _process_single_transaction(
        self, tx: dict, transaction_type: str
    ) -> dict | None:
        """Process a single transaction to calculate forward performance."""
        try:
            ticker = tx["ticker"]
            transaction_price = float(tx["price"])
            transaction_date = datetime.fromisoformat(tx["timestamp"])

            # Get forward-looking prices at 30, 60, 90 trading days
            forward_prices = self._get_forward_prices(
                ticker, transaction_date, [30, 60, 90]
            )

            # Calculate price changes
            return {
                "ticker": ticker,
                "transaction_type": transaction_type,
                "transaction_date": transaction_date,
                "transaction_price": transaction_price,
                "shares": float(tx["shares"]),
                "forward_30d_return": self._calculate_return(
                    transaction_price, forward_prices.get(30)
                ),
                "forward_60d_return": self._calculate_return(
                    transaction_price, forward_prices.get(60)
                ),
                "forward_90d_return": self._calculate_return(
                    transaction_price, forward_prices.get(90)
                ),
            }

        except Exception as e:
            self.logger.exception(
                "Failed to calculate performance for transaction: %s", str(e)
            )
            return None

    def _get_forward_prices(
        self, ticker: str, start_date: datetime, trading_days: list[int]
    ) -> dict[int, float]:
        """
        Get closing prices at specified trading days forward from start_date with caching.

        Args:
            ticker: Stock ticker
            start_date: Starting date
            trading_days: List of trading days forward (e.g., [30, 60, 90])

        Returns:
            Dictionary mapping trading days to closing prices
        """
        try:
            start_date_str = start_date.strftime("%Y-%m-%d")
            # Calculate end date for the query (start_date + 140 days to ensure we get enough trading days)
            end_date_for_query = start_date + timedelta(days=140)
            end_date_str = end_date_for_query.strftime("%Y-%m-%d")

            # Check cache first
            cached_market_data = self._get_cached_market_data(
                ticker, start_date, end_date_for_query
            )

            if cached_market_data is None:
                # Query market data for this ticker
                response = self.market_data_table.query(
                    KeyConditionExpression=Key("ticker").eq(ticker)
                    & Key("trading_date").between(start_date_str, end_date_str),
                    FilterExpression=Key("data_type").eq(
                        "historical"
                    ),  # Only get historical data
                    ScanIndexForward=True,  # Ascending order by date
                )

                market_data = response.get("Items", [])

                # Handle pagination
                while "LastEvaluatedKey" in response:
                    response = self.market_data_table.query(
                        KeyConditionExpression=Key("ticker").eq(ticker)
                        & Key("trading_date").between(start_date_str, end_date_str),
                        FilterExpression=Key("data_type").eq("historical"),
                        ScanIndexForward=True,
                        ExclusiveStartKey=response["LastEvaluatedKey"],
                    )
                    market_data.extend(response.get("Items", []))

                # Cache the market data
                self._cache_market_data(
                    ticker, start_date, end_date_for_query, market_data
                )
            else:
                market_data = cached_market_data

            if not market_data:
                self.logger.warning(
                    "No market data found for %s from %s", ticker, start_date_str
                )
                return {}

            # Sort by date for consistent indexing
            market_data.sort(key=lambda x: x["trading_date"])

            # Extract forward prices using generator for memory efficiency
            forward_prices = {}
            max_days = max(trading_days) if trading_days else 0

            if len(market_data) >= max_days:
                for days in trading_days:
                    if days <= len(market_data):
                        # Get the price at the specified trading day (0-indexed, so days-1)
                        price_data = market_data[days - 1]
                        closing_price = float(
                            price_data.get(
                                "close_price",
                                price_data.get(
                                    "closing_price",
                                    price_data.get("close", price_data.get("Close", 0)),
                                ),
                            )
                        )
                        if closing_price > 0:
                            forward_prices[days] = closing_price
                            self.logger.debug(
                                "Found forward price for %s at %s days: $%s",
                                ticker,
                                days,
                                closing_price,
                            )
                        else:
                            self.logger.warning(
                                "Invalid closing price for %s at %s days: %s",
                                ticker,
                                days,
                                closing_price,
                            )
                    else:
                        self.logger.warning(
                            "Not enough market data for %s at %s days (have %s days)",
                            ticker,
                            days,
                            len(market_data),
                        )
            else:
                self.logger.warning(
                    "Insufficient market data for %s: need %s days, have %s days",
                    ticker,
                    max_days,
                    len(market_data),
                )

            return forward_prices

        except Exception as e:
            self.logger.exception(
                "Failed to get forward prices for %s: %s", ticker, str(e)
            )
            return {}

    def _calculate_return(
        self, initial_price: float, final_price: float | None
    ) -> float | None:
        """Calculate return between two prices."""
        if final_price is None or initial_price <= 0:
            return None

        return (final_price - initial_price) / initial_price

    def _calculate_aggregate_metrics(
        self, buy_performances: list[dict], sell_performances: list[dict]
    ) -> TimeBasedPerformanceMetrics:
        """Calculate aggregate metrics from individual transaction performances."""

        # Calculate averages by transaction type and period
        buy_30d_avg = self._calculate_average_return(
            buy_performances, "forward_30d_return"
        )
        buy_60d_avg = self._calculate_average_return(
            buy_performances, "forward_60d_return"
        )
        buy_90d_avg = self._calculate_average_return(
            buy_performances, "forward_90d_return"
        )

        sell_30d_avg = self._calculate_average_return(
            sell_performances, "forward_30d_return"
        )
        sell_60d_avg = self._calculate_average_return(
            sell_performances, "forward_60d_return"
        )
        sell_90d_avg = self._calculate_average_return(
            sell_performances, "forward_90d_return"
        )

        return TimeBasedPerformanceMetrics(
            buy_30d_avg_price_return=buy_30d_avg,
            buy_60d_avg_price_return=buy_60d_avg,
            buy_90d_avg_price_return=buy_90d_avg,
            sell_30d_avg_price_return=sell_30d_avg,
            sell_60d_avg_price_return=sell_60d_avg,
            sell_90d_avg_price_return=sell_90d_avg,
        )

    def _calculate_average_return(
        self, performances: list[dict], return_field: str
    ) -> float:
        """Calculate average return for a specific field."""
        returns = [p[return_field] for p in performances if p[return_field] is not None]
        return mean(returns) if returns else 0.0


class BehavioralAttributionService:
    """
    Service for analyzing behavioral biases and sizing decisions in investment portfolios.

    This service orchestrates the analysis using specialized calculators and persists
    results through a repository pattern.

    Focuses on:
    1. Disposition effect analysis (realized vs unrealized gains/losses)
    2. Win rate analysis of positions
    3. Sizing efficiency and diversification metrics
    4. Time-based performance tracking
    """

    def __init__(
        self,
        repository: BehavioralAttributionRepository | None = None,
        portfolio_data_service: PortfolioDataService | None = None,
        config: BehavioralAttributionConfig | None = None,
        enable_threading: bool = True,
    ) -> None:
        self.logger = logger
        self.config = config or BehavioralAttributionConfig()
        self.repository = repository or DynamoDBBehavioralAttributionRepository(
            self.config
        )
        self.portfolio_data_service = portfolio_data_service or PortfolioDataService(
            self.config
        )
        self.enable_threading = enable_threading

        # Initialize calculators
        self.disposition_calculator = DispositionEffectCalculator()
        # self.sizing_calculator = SizingEfficiencyCalculator()
        self.win_rate_calculator = WinRateCalculator(behavioral_service=self)
        self.performance_calculator = TimeBasedPerformanceCalculator(
            self.config, enable_threading
        )

    def analyze_portfolio_behavior(
        self,
        portfolio_id: str,
        user_id: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        benchmark_portfolio: SyntheticPortfolio | None = None,
        limit: int = 0,  # 0 means no limit - analyze all available data
        use_streaming: bool = False,  # Use simple processing by default for better performance
    ) -> list[BehavioralAttributionSnapshot]:
        """
        Analyze behavioral attribution for a portfolio by querying snapshots from DynamoDB.

        Args:
            portfolio_id: Portfolio identifier to analyze
            user_id: User identifier
            start_date: Optional start date for analysis period
            end_date: Optional end date for analysis period
            benchmark_portfolio: Optional synthetic portfolio for comparison
            limit: Maximum number of snapshots to analyze
            use_streaming: Whether to use streaming processing (recommended for large datasets)

        Returns:
            List of behavioral attribution snapshots

        Raises:
            ValueError: If portfolio not found or insufficient data
        """
        self.logger.info(
            "Starting behavioral attribution analysis for portfolio %s", portfolio_id
        )

        if use_streaming:
            # Use streaming approach for better performance
            return self._analyze_portfolio_behavior_streaming(
                portfolio_id, user_id, start_date, end_date, benchmark_portfolio, limit
            )
        # Legacy approach - load all data into memory
        portfolio_snapshots = self.portfolio_data_service.get_portfolio_snapshots(
            portfolio_id=portfolio_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )

        if not portfolio_snapshots:
            msg = f"No portfolio snapshots found for portfolio_id: {portfolio_id}"
            raise ValueError(msg)

        return self.run_behavioral_attribution_pipeline(
            portfolio_snapshots=portfolio_snapshots,
            user_id=user_id,
            benchmark_portfolio=benchmark_portfolio,
        )

    def _analyze_portfolio_behavior_streaming(
        self,
        portfolio_id: str,
        user_id: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        benchmark_portfolio: SyntheticPortfolio | None = None,
        limit: int = 0,
    ) -> list[BehavioralAttributionSnapshot]:
        """Streaming analysis that processes portfolios in batches."""

        # Get portfolio snapshots using streaming approach
        portfolio_generator = (
            self.portfolio_data_service.get_portfolio_snapshots_streaming(
                portfolio_id=portfolio_id,
                start_date=start_date,
                end_date=end_date,
                limit=limit,
                batch_size=50,  # Process in batches of 50
            )
        )

        all_snapshots = []
        batch_count = 0

        for portfolio_batch in portfolio_generator:
            batch_count += 1
            self.logger.info(
                "Processing batch %s with %s portfolios",
                batch_count,
                len(portfolio_batch),
            )

            if len(portfolio_batch) < 2:
                continue  # Need at least 2 snapshots for comparison

            # Process this batch
            batch_snapshots = list(
                self.run_behavioral_attribution_pipeline_generator(
                    portfolio_snapshots=portfolio_batch,
                    user_id=user_id,
                    benchmark_portfolio=benchmark_portfolio,
                )
            )

            all_snapshots.extend(batch_snapshots)

            # Log progress
            self.logger.info(
                "Completed batch %s: %s snapshots processed",
                batch_count,
                len(batch_snapshots),
            )

        return all_snapshots

    def run_behavioral_attribution_pipeline(
        self,
        portfolio_snapshots: list[Portfolio],
        user_id: str,
        benchmark_portfolio: SyntheticPortfolio | None = None,
    ) -> list[BehavioralAttributionSnapshot]:
        """
        Optimized pipeline that separates time-based performance calculation from daily metrics.

        This approach:
        1. Runs daily behavioral metrics (disposition, win rate) for each snapshot
        2. Runs time-based performance calculation once using pandas vectorization
        3. Joins the results back together

        Args:
            portfolio_snapshots: List of Portfolio objects ordered by date
            user_id: User identifier
            benchmark_portfolio: Optional synthetic portfolio for comparison

        Returns:
            List of behavioral attribution snapshots
        """
        self.logger.info(
            "Starting optimized behavioral attribution pipeline for %s snapshots",
            len(portfolio_snapshots),
        )

        # Step 1: Run daily behavioral metrics (excluding time-based performance)
        daily_snapshots = list(
            self.run_daily_behavioral_metrics_generator(
                portfolio_snapshots, user_id, benchmark_portfolio
            )
        )

        # Step 2: Run time-based performance calculation once for all snapshots
        time_performance_results = self._calculate_bulk_time_performance(
            portfolio_snapshots, user_id
        )

        # Step 3: Join time performance results back to daily snapshots
        final_snapshots = self._merge_time_performance_results(
            daily_snapshots, time_performance_results
        )

        self.logger.info(
            "Completed optimized behavioral attribution pipeline: %s snapshots processed",
            len(final_snapshots),
        )
        return final_snapshots

    def _calculate_bulk_time_performance(
        self, portfolio_snapshots: list[Portfolio], user_id: str
    ) -> dict[str, TimeBasedPerformanceMetrics]:
        """
        Calculate time-based performance for all snapshots efficiently using pandas.

        This method:
        1. Gets all transactions once
        2. Gets all market data once
        3. Calculates time performance for each snapshot date using vectorized operations

        Returns:
            Dictionary mapping "portfolio_id|trading_date" to TimeBasedPerformanceMetrics
        """
        try:
            self.logger.info(
                "Starting bulk time-based performance calculation using pandas"
            )
            start_time = time.time()

            if not portfolio_snapshots:
                return {}

            portfolio_id = portfolio_snapshots[0].portfolio_id

            # Get all transactions for the portfolio (up to the latest snapshot date)
            max_date = max(snapshot.trading_date for snapshot in portfolio_snapshots)
            all_transactions = self.performance_calculator._get_portfolio_transactions(
                portfolio_id, user_id, max_date
            )

            if not all_transactions:
                self.logger.warning(
                    "No transactions found for portfolio %s", portfolio_id
                )
                return {}

            # Use the pandas-based calculation for each snapshot date
            results = {}

            for snapshot in portfolio_snapshots:
                snapshot_date = snapshot.trading_date

                # Filter transactions up to this snapshot date
                snapshot_transactions = [
                    tx
                    for tx in all_transactions
                    if datetime.fromisoformat(tx["timestamp"])
                    .replace(tzinfo=None)
                    .date()
                    <= snapshot_date.date()
                ]

                if not snapshot_transactions:
                    # No transactions for this date, use empty metrics
                    key = (
                        f"{snapshot.portfolio_id}|{snapshot_date.strftime('%Y-%m-%d')}"
                    )
                    results[key] = TimeBasedPerformanceMetrics()
                    continue

                # Calculate time performance for this specific snapshot date
                time_performance = (
                    self.performance_calculator._calculate_performance_with_pandas(
                        snapshot_transactions, snapshot_date
                    )
                )

                key = f"{snapshot.portfolio_id}|{snapshot_date.strftime('%Y-%m-%d')}"
                results[key] = time_performance

                self.logger.debug(
                    f"Calculated time performance for {snapshot_date}: "
                    f"30d={time_performance.buy_30d_avg_price_return:.4f}, "
                    f"60d={time_performance.buy_60d_avg_price_return:.4f}, "
                    f"90d={time_performance.buy_90d_avg_price_return:.4f}"
                )

            calculation_time = time.time() - start_time
            self.logger.info(
                "Bulk time-based performance calculation completed in %s seconds for %s snapshots",
                calculation_time,
                len(portfolio_snapshots),
            )

            return results

        except Exception as e:
            self.logger.exception(
                "Error in bulk time performance calculation: %s", str(e)
            )
            return {}

    def _merge_time_performance_results(
        self,
        daily_snapshots: list[BehavioralAttributionSnapshot],
        time_performance_results: dict[str, TimeBasedPerformanceMetrics],
    ) -> list[BehavioralAttributionSnapshot]:
        """
        Merge time-based performance results back into daily snapshots.
        """
        try:
            merged_snapshots = []

            for snapshot in daily_snapshots:
                # Create lookup key
                key = f"{snapshot.portfolio_id}|{snapshot.trading_date.strftime('%Y-%m-%d')}"

                # Get time performance for this snapshot
                time_performance = time_performance_results.get(
                    key, TimeBasedPerformanceMetrics()
                )

                # Create new snapshot with time performance
                merged_snapshot = BehavioralAttributionSnapshot(
                    portfolio_id=snapshot.portfolio_id,
                    trading_date=snapshot.trading_date,
                    user_id=snapshot.user_id,
                    analysis_timestamp=snapshot.analysis_timestamp,
                    synthetic_portfolio_id=snapshot.synthetic_portfolio_id,
                    disposition_effect=snapshot.disposition_effect,
                    win_rate_analysis=snapshot.win_rate_analysis,
                    time_based_performance=time_performance,  # Updated with bulk calculation
                    growth_score=snapshot.growth_score,
                    behavioral_skill_score=snapshot.behavioral_skill_score,
                    key_biases=snapshot.key_biases,
                    growth_trend=snapshot.growth_trend,
                    key_insights=snapshot.key_insights,
                )

                merged_snapshots.append(merged_snapshot)

            self.logger.info(
                "Successfully merged time performance results for %s snapshots",
                len(merged_snapshots),
            )
            return merged_snapshots

        except Exception as e:
            self.logger.exception("Error merging time performance results: %s", str(e))
            return daily_snapshots  # Return original snapshots if merge fails

    def run_daily_behavioral_metrics_generator(
        self,
        portfolio_snapshots: list[Portfolio],
        user_id: str,
        benchmark_portfolio: SyntheticPortfolio | None = None,
    ) -> Generator[BehavioralAttributionSnapshot, None, None]:
        """
        Generator-based pipeline for memory-efficient processing.

        Yields behavioral attribution snapshots one at a time instead of loading all into memory.
        """
        if len(portfolio_snapshots) < 2:
            msg = "At least 2 portfolio snapshots required for behavioral analysis"
            raise ValueError(msg)

        # Validate input data
        self._validate_portfolio_snapshots(portfolio_snapshots)

        # Sort snapshots by date
        sorted_snapshots = sorted(portfolio_snapshots, key=lambda p: p.trading_date)

        self.logger.info(
            "Starting behavioral attribution pipeline for %s snapshots",
            len(sorted_snapshots),
        )

        # Process each snapshot (starting from the second one to have comparison data)
        for i in range(1, len(sorted_snapshots)):
            try:
                current_portfolio = sorted_snapshots[i]
                previous_portfolio = sorted_snapshots[i - 1]

                # Use only the last 10 snapshots for historical context to save memory
                historical_start = max(0, i - 9)
                historical_context = sorted_snapshots[historical_start : i + 1]

                # Create behavioral attribution snapshot
                snapshot = self._create_behavioral_snapshot(
                    current_portfolio=current_portfolio,
                    previous_portfolio=previous_portfolio,
                    historical_context=historical_context,
                    user_id=user_id,
                    benchmark_portfolio=benchmark_portfolio,
                )

                # Persist snapshot immediately to avoid memory buildup
                self.repository.save_snapshot(snapshot)

                self.logger.debug(
                    "Processed behavioral attribution for %s",
                    current_portfolio.trading_date,
                )

                # Yield the snapshot for streaming processing
                yield snapshot

            except Exception as e:
                self.logger.exception("Failed to process snapshot %s: %s", i, str(e))
                # Continue processing other snapshots
                continue

    def get_behavioral_attribution_history(
        self,
        portfolio_id: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 100,
    ) -> list[BehavioralAttributionSnapshot]:
        """Retrieve behavioral attribution history."""
        return self.repository.get_snapshots(portfolio_id, start_date, end_date, limit)

    def _validate_portfolio_snapshots(self, snapshots: list[Portfolio]) -> None:
        """Validate portfolio snapshots for analysis."""
        if not snapshots:
            msg = "Portfolio snapshots list cannot be empty"
            raise ValueError(msg)

        # Check for consistent portfolio_id
        portfolio_ids = {snapshot.portfolio_id for snapshot in snapshots}
        if len(portfolio_ids) > 1:
            msg = (
                f"All snapshots must have the same portfolio_id. Found: {portfolio_ids}"
            )
            raise ValueError(msg)

        # Check for valid dates
        for snapshot in snapshots:
            if not snapshot.trading_date:
                msg = "All snapshots must have valid trading_date"
                raise ValueError(msg)
            if snapshot.total_market_value < 0:
                msg = "Portfolio total_market_value cannot be negative"
                raise ValueError(msg)

    def _create_behavioral_snapshot(
        self,
        current_portfolio: Portfolio,
        previous_portfolio: Portfolio,
        historical_context: list[Portfolio],
        user_id: str,
        benchmark_portfolio: SyntheticPortfolio | None = None,
        fast_mode: bool = True,
    ) -> BehavioralAttributionSnapshot:
        """Create a complete behavioral attribution snapshot using specialized calculators."""

        import time

        # Calculate all behavioral metrics using specialized calculators with timing
        start_time = time.time()
        disposition_metrics = self.disposition_calculator.calculate(
            previous_portfolio, current_portfolio
        )
        disposition_time = time.time() - start_time

        # start_time = time.time()
        # sizing_metrics = self.sizing_calculator.calculate(current_portfolio, self.config)
        # sizing_time = time.time() - start_time

        start_time = time.time()
        win_rate_metrics = self.win_rate_calculator.calculate(
            previous_portfolio, current_portfolio
        )
        win_rate_time = time.time() - start_time

        # Time-based performance will be calculated separately in bulk
        performance_metrics = TimeBasedPerformanceMetrics()  # Empty placeholder
        performance_time = 0.0

        self.logger.info(
            f"Calculator timings - Disposition: {disposition_time:.3f}s, "
            # f"Sizing: {sizing_time:.3f}s, "
            f" Win Rate: {win_rate_time:.3f}s, "
            f"Performance: {performance_time:.3f}s"
        )

        # Calculate derived metrics (optimized for fast mode)
        if fast_mode and len(historical_context) > 5:
            # Use only recent history for faster processing
            recent_context = historical_context[-5:]
            growth_score = self._calculate_growth_score(recent_context)
        else:
            growth_score = self._calculate_growth_score(historical_context)

        behavioral_skill_score = self._calculate_behavioral_skill_score(
            disposition_metrics, win_rate_metrics, current_portfolio
        )

        # Generate insights
        key_biases = self._identify_key_biases(
            disposition_metrics, win_rate_metrics, current_portfolio
        )
        key_insights = self._generate_key_insights(growth_score, behavioral_skill_score)

        # Create snapshot
        return BehavioralAttributionSnapshot(
            portfolio_id=current_portfolio.portfolio_id,
            trading_date=current_portfolio.trading_date,
            user_id=user_id,
            synthetic_portfolio_id=benchmark_portfolio.portfolio_id
            if benchmark_portfolio
            else None,
            disposition_effect=disposition_metrics,
            # sizing_efficiency=sizing_metrics,
            win_rate_analysis=win_rate_metrics,
            time_based_performance=performance_metrics,
            growth_score=growth_score,
            behavioral_skill_score=behavioral_skill_score,
            key_biases=key_biases,
            # sizing_category="disabled",  # Sizing efficiency disabled
            growth_trend=self._categorize_growth_trend(growth_score),
            key_insights=key_insights,
        )

    # Utility methods for scoring and categorization

    def _calculate_growth_score(self, historical_context: list[Portfolio]) -> float:
        """Calculate growth score based on historical context."""
        if len(historical_context) < 2:
            return 0.0

        try:
            # Simple growth calculation based on portfolio value growth
            recent_values = [p.total_market_value for p in historical_context[-3:]]
            if len(recent_values) >= 2 and recent_values[0] > 0:
                growth_rate = (recent_values[-1] - recent_values[0]) / recent_values[0]
                # Clamp between -1 and 1 to avoid extreme values
                return max(-1.0, min(1.0, growth_rate))

            return 0.0
        except (ZeroDivisionError, OverflowError, ValueError):
            return 0.0

    def _calculate_behavioral_skill_score(
        self,
        disposition_metrics: DispositionEffectMetrics,
        win_rate_metrics: WinRateMetrics,
        current_portfolio: Portfolio,
    ) -> float:
        """Calculate overall behavioral skill score using configuration weights."""

        # Components of behavioral skill (0-1 scale, higher is better)
        disposition_skill = (
            1 - disposition_metrics.disposition_bias_score
        )  # Lower bias is better
        win_rate_skill = win_rate_metrics.overall_win_rate

        # Use active return contribution directly from portfolio if available
        active_weight_skill = 0.5  # Default neutral score
        if current_portfolio.positions:
            total_active_return = sum(
                pos.active_return_contribution
                for pos in current_portfolio.positions.values()
            )
            # Normalize active return to 0-1 scale using config
            range_size = self.config.ACTIVE_RETURN_MAX - self.config.ACTIVE_RETURN_MIN
            active_weight_skill = max(
                0.0,
                min(
                    1.0,
                    (total_active_return - self.config.ACTIVE_RETURN_MIN) / range_size,
                ),
            )

        # Weighted average using config weights
        behavioral_skill = (
            disposition_skill * self.config.DISPOSITION_SKILL_WEIGHT
            + win_rate_skill * self.config.WIN_RATE_SKILL_WEIGHT
            + active_weight_skill * self.config.ACTIVE_WEIGHT_SKILL_WEIGHT
        )

        return max(0.0, min(1.0, behavioral_skill))

    def _identify_key_biases(
        self,
        disposition_metrics: DispositionEffectMetrics,
        win_rate_metrics: WinRateMetrics,
        current_portfolio: Portfolio,
    ) -> list[str]:
        """Identify key behavioral biases using configuration thresholds."""
        biases = []

        if (
            disposition_metrics.disposition_bias_score
            > self.config.DISPOSITION_BIAS_THRESHOLD
        ):
            biases.append("disposition_effect")

        if win_rate_metrics.overall_win_rate < self.config.POOR_WIN_RATE_THRESHOLD:
            biases.append("poor_position_selection")

        if win_rate_metrics.win_loss_ratio < 1.0:
            biases.append("asymmetric_risk_reward")

        # Check active weight performance directly from portfolio
        if current_portfolio.positions:
            total_active_return = sum(
                pos.active_return_contribution
                for pos in current_portfolio.positions.values()
            )
            if total_active_return < self.config.POOR_ACTIVE_RETURN_THRESHOLD:
                biases.append("poor_active_weight_decisions")

        return biases

    def _generate_key_insights(
        self,
        # sizing_metrics: SizingEfficiencyMetrics,
        growth_score: float,
        behavioral_skill_score: float,
    ) -> list[str]:
        """Generate key insights from the analysis."""
        insights = []

        # COMMENTED OUT: Sizing efficiency insights - position weights not ready
        # # Position count and diversification insights (combined logic)
        # if sizing_metrics.total_positions == 0:
        #     insights.append("No positions detected - portfolio appears empty")
        # elif sizing_metrics.total_positions == 1:
        #     insights.append("Portfolio is completely undiversified with only one position")
        #     insights.append("Critical: Add more positions to reduce concentration risk")
        # elif sizing_metrics.total_positions < 5:
        #     insights.append("Low diversification - consider adding more positions")
        #     if sizing_metrics.max_position_size > 0.4:
        #         insights.append("High concentration in largest position")
        # elif sizing_metrics.total_positions > 20:
        #     insights.append("High position count may indicate over-diversification")
        #     insights.append("Consider consolidating into your best conviction ideas")
        # else:
        #     # 5-20 positions: evaluate actual diversification
        #     if sizing_metrics.diversification_score > 0.8 and sizing_metrics.max_position_size < 0.2:
        #         insights.append("Well-diversified portfolio with balanced position sizes")
        #     elif sizing_metrics.diversification_score < 0.5:
        #         insights.append("High concentration risk despite multiple positions")
        #     elif sizing_metrics.max_position_size > 0.3:
        #         insights.append("Large position concentration may increase portfolio risk")

        # Growth insights
        if growth_score > 0.1:
            insights.append("Strong portfolio growth trend")
        elif growth_score < -0.1:
            insights.append("Portfolio showing decline - review strategy")

        # Behavioral skill insights
        if behavioral_skill_score > 0.7:
            insights.append("Strong behavioral discipline demonstrated")
        elif behavioral_skill_score < 0.4:
            insights.append("Behavioral biases may be impacting performance")

        # COMMENTED OUT: Sizing efficiency insights - position weights not ready
        # # Sizing efficiency insights
        # if sizing_metrics.sizing_efficiency_score > 0.8:
        #     insights.append("Excellent position sizing efficiency")
        # elif sizing_metrics.sizing_efficiency_score < 0.3:
        #     insights.append("Position sizing could be optimized")

        # Placeholder insight while sizing is disabled
        insights.append(
            "Position sizing analysis temporarily disabled - position weights being recalibrated"
        )

        return insights

    # COMMENTED OUT: Sizing skill categorization - position weights not ready
    # def _categorize_sizing_skill(self, efficiency_score: float) -> str:
    #     """Categorize sizing skill level."""
    #     if efficiency_score > 0.8:
    #         return "expert"
    #     elif efficiency_score > 0.6:
    #         return "advanced"
    #     elif efficiency_score > 0.4:
    #         return "intermediate"
    #     elif efficiency_score > 0.2:
    #         return "beginner"
    #     else:
    #         return "needs_improvement"

    def _categorize_growth_trend(self, growth_score: float) -> str:
        """Categorize growth trend."""
        if growth_score > 0.1:
            return "strong_growth"
        if growth_score > 0.05:
            return "moderate_growth"
        if growth_score > -0.05:
            return "stable"
        if growth_score > -0.1:
            return "moderate_decline"
        return "strong_decline"
