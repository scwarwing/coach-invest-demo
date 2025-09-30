"""
Lightweight Synthetic Portfolio domain models for AWS Lambda functions.

Optimized versions with minimal dependencies and DynamoDB compatibility.
Designed for benchmark comparison against user portfolios with daily return tracking.
"""

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, validator

# Constants for Lambda environment
MIN_ALLOCATION_WEIGHT = 0.0
MAX_ALLOCATION_WEIGHT = 1.0
ALLOCATION_SUM_TOLERANCE = 0.01
SYNTHETIC_BASE_VALUE = 100000.0  # Standard base value for synthetic portfolios


class SyntheticPortfolio(BaseModel):
    """
    Synthetic portfolio model for benchmark comparison.

    Creates a benchmark portfolio with target allocations that rebalances daily
    to maintain exact weights. Used for active fund management comparison.
    """

    synthetic_portfolio_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    portfolio_id: str = Field(
        ..., description="Associated user portfolio ID for comparison"
    )
    user_id: str
    creation_method: Literal[
        "user_defined", "llm_generated", "market_cap_weighted", "equal_weighted"
    ]

    # Portfolio composition - weights must sum to 1.0
    target_allocations: dict[str, float] = Field(
        ..., description="Target weights {ticker: weight} that sum to 1.0"
    )

    # Performance metrics
    daily_return: float = Field(default=0.0, description="Most recent daily return")
    cumulative_return: float = Field(
        default=0.0, description="Cumulative return since inception"
    )

    # Metadata
    description: str
    strategy_rationale: str | None = None
    created_date: datetime = Field(default_factory=lambda: datetime.now(UTC))
    last_updated: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @validator("target_allocations")
    def validate_allocations(self, v: dict[str, float]) -> dict[str, float]:
        """Validate that allocations sum to 1.0 and are within valid range."""
        if not v:
            msg = "Target allocations cannot be empty"
            raise ValueError(msg)

        total = sum(v.values())
        if abs(total - 1.0) > ALLOCATION_SUM_TOLERANCE:
            msg = f"Target allocations must sum to 1.0, got {total}"
            raise ValueError(msg)

        for ticker, weight in v.items():
            if not (MIN_ALLOCATION_WEIGHT <= weight <= MAX_ALLOCATION_WEIGHT):
                msg = f"Weight for {ticker} must be between 0.0 and 1.0, got {weight}"
                raise ValueError(msg)

        return v

    @property
    def total_allocation(self) -> float:
        """Total allocation across all positions (should always be 1.0)."""
        return sum(self.target_allocations.values())

    @property
    def number_of_positions(self) -> int:
        """Number of positions in the synthetic portfolio."""
        return len(self.target_allocations)

    @property
    def tickers(self) -> list[str]:
        """List of tickers in the synthetic portfolio."""
        return list(self.target_allocations.keys())

    def calculate_daily_return_from_market_data(
        self, market_data_service, trading_date: str
    ) -> float:
        """
        Calculate daily return using market data service.

        Args:
            market_data_service: Service to fetch price data
            trading_date: Date for which to calculate return (YYYY-MM-DD)

        Returns:
            Daily return as decimal (e.g., 0.05 for 5%)
        """
        try:
            daily_return = 0.0

            for ticker, weight in self.target_allocations.items():
                # Get price return from market data service
                price_return = market_data_service.get_daily_return(
                    ticker, trading_date
                )
                if price_return is not None:
                    daily_return += weight * price_return

            return daily_return

        except Exception:
            return 0.0

    def calculate_cumulative_return_from_market_data(
        self, market_data_service, start_date: str, end_date: str
    ) -> float:
        """
        Calculate cumulative return using market data service.

        Args:
            market_data_service: Service to fetch price data
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)

        Returns:
            Cumulative return as decimal
        """
        try:
            cumulative_return = 0.0

            for ticker, weight in self.target_allocations.items():
                # Get cumulative return from market data service
                ticker_return = market_data_service.get_cumulative_return(
                    ticker, start_date, end_date
                )
                if ticker_return is not None:
                    cumulative_return += weight * ticker_return

            return cumulative_return

        except Exception:
            return 0.0

    @validator("created_date", "last_updated")
    def validate_timestamps(self, v: datetime) -> datetime:
        """Ensure timestamps have timezone info."""
        if v.tzinfo is None:
            v = v.replace(tzinfo=UTC)
        return v

    def to_dynamodb_item(self) -> dict[str, Any]:
        """Convert to DynamoDB item format."""
        return {
            "synthetic_portfolio_id": self.synthetic_portfolio_id,
            "portfolio_id": self.portfolio_id,
            "user_id": self.user_id,
            "creation_method": self.creation_method,
            "target_allocations": self.target_allocations,
            "daily_return": self.daily_return,
            "cumulative_return": self.cumulative_return,
            "description": self.description,
            "strategy_rationale": self.strategy_rationale,
            "created_date": self.created_date.isoformat(),
            "last_updated": self.last_updated.isoformat(),
            "total_allocation": self.total_allocation,
            "number_of_positions": self.number_of_positions,
            "tickers": self.tickers,
        }

    @classmethod
    def from_dynamodb_item(cls, item: dict[str, Any]) -> "SyntheticPortfolio":
        """Create SyntheticPortfolio from DynamoDB item."""
        return cls(
            synthetic_portfolio_id=item["synthetic_portfolio_id"],
            portfolio_id=item["portfolio_id"],
            user_id=item["user_id"],
            creation_method=item["creation_method"],
            target_allocations=cls._clean_dynamodb_types(
                item["target_allocations"]
            ),  # Clean dict field
            daily_return=float(item.get("daily_return", 0.0)),
            cumulative_return=float(item.get("cumulative_return", 0.0)),
            description=item["description"],
            strategy_rationale=item.get("strategy_rationale"),
            created_date=datetime.fromisoformat(item["created_date"]),
            last_updated=datetime.fromisoformat(item["last_updated"]),
        )

    @staticmethod
    def _clean_dynamodb_types(obj):
        """Clean DynamoDB type descriptors from lists and dicts only."""
        if isinstance(obj, dict):
            # Check if this is a DynamoDB type descriptor
            if len(obj) == 1 and next(iter(obj.keys())) in ["S", "N", "M", "L"]:
                type_key = next(iter(obj.keys()))
                value = obj[type_key]

                if type_key == "N":
                    return float(value)
                if type_key == "S":
                    return str(value)
                if type_key == "M":
                    return SyntheticPortfolio._clean_dynamodb_types(value)
                if type_key == "L":
                    return [
                        SyntheticPortfolio._clean_dynamodb_types(item) for item in value
                    ]
            else:
                return {
                    k: SyntheticPortfolio._clean_dynamodb_types(v)
                    for k, v in obj.items()
                }
        elif isinstance(obj, list):
            return [SyntheticPortfolio._clean_dynamodb_types(v) for v in obj]

        return obj


class SyntheticPortfolioSnapshot(BaseModel):
    """
    Daily snapshot of synthetic portfolio performance.

    Captures the daily return, cumulative return, and individual ticker
    performance for benchmark comparison against user portfolios.
    Contains all fields from SyntheticPortfolio plus snapshot-specific metrics.
    """

    # Primary identifiers - aligned with SyntheticPortfolio
    synthetic_portfolio_id: str = Field(
        ..., description="Synthetic portfolio identifier"
    )
    portfolio_id: str = Field(
        ..., description="Associated user portfolio ID for comparison"
    )
    trading_date: datetime = Field(
        default_factory=lambda: datetime.now(UTC).replace(
            hour=0, minute=0, second=0, microsecond=0
        ),
        description="Trading date of this snapshot",
    )

    # Portfolio metadata - same as SyntheticPortfolio
    user_id: str
    creation_method: Literal[
        "user_defined", "llm_generated", "market_cap_weighted", "equal_weighted"
    ]
    description: str
    strategy_rationale: str | None = None

    # Portfolio composition - same as SyntheticPortfolio
    target_position_weights: dict[str, float] = Field(
        ..., description="Target position weights {ticker: weight} that sum to 1.0"
    )

    # Performance metrics - calculated from market data
    daily_return: float = Field(
        default=0.0, description="Daily return of synthetic portfolio"
    )
    cumulative_return: float = Field(
        default=0.0, description="Cumulative return since inception"
    )

    # Risk metrics - snapshot-specific
    volatility: float = Field(default=0.0, ge=0.0, description="Annualized volatility")

    # Timestamps - aligned with SyntheticPortfolio
    created_date: datetime = Field(default_factory=lambda: datetime.now(UTC))
    last_updated: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # Properties
    @property
    def total_allocation(self) -> float:
        """Total allocation across all positions (should always be 1.0)."""
        return sum(self.target_position_weights.values())

    @property
    def number_of_positions(self) -> int:
        """Number of positions in the synthetic portfolio."""
        return len(self.target_position_weights)

    @property
    def tickers(self) -> list[str]:
        """List of tickers in the synthetic portfolio."""
        return list(self.target_position_weights.keys())

    @validator("trading_date")
    def validate_trading_date(self, v: datetime) -> datetime:
        """Normalize trading date."""
        if v.tzinfo is None:
            v = v.replace(tzinfo=UTC)
        return v.replace(hour=0, minute=0, second=0, microsecond=0)

    @validator("target_position_weights")
    def validate_position_weights(self, v: dict[str, float]) -> dict[str, float]:
        """Validate that position weights sum to 1.0 and are within valid range."""
        if not v:
            msg = "Target position weights cannot be empty"
            raise ValueError(msg)

        total = sum(v.values())
        if abs(total - 1.0) > ALLOCATION_SUM_TOLERANCE:
            msg = f"Target position weights must sum to 1.0, got {total}"
            raise ValueError(msg)

        for ticker, weight in v.items():
            if not (MIN_ALLOCATION_WEIGHT <= weight <= MAX_ALLOCATION_WEIGHT):
                msg = f"Weight for {ticker} must be between 0.0 and 1.0, got {weight}"
                raise ValueError(msg)

        return v

    @validator("created_date", "last_updated")
    def validate_timestamps(self, v: datetime) -> datetime:
        """Ensure timestamps have timezone info."""
        if v.tzinfo is None:
            v = v.replace(tzinfo=UTC)
        return v

    def to_dynamodb_item(self) -> dict[str, Any]:
        """Convert to DynamoDB item format."""
        return {
            # Primary identifiers
            "synthetic_portfolio_id": self.synthetic_portfolio_id,
            "portfolio_id": self.portfolio_id,
            "trading_date": self.trading_date.strftime("%Y-%m-%d"),
            # Portfolio metadata - same as SyntheticPortfolio
            "user_id": self.user_id,
            "creation_method": self.creation_method,
            "description": self.description,
            "strategy_rationale": self.strategy_rationale,
            # Portfolio composition
            "target_position_weights": self.target_position_weights,
            # Performance metrics
            "daily_return": self.daily_return,
            "cumulative_return": self.cumulative_return,
            "volatility": self.volatility,
            # Timestamps
            "created_date": self.created_date.isoformat(),
            "last_updated": self.last_updated.isoformat(),
            # Computed properties
            "total_allocation": self.total_allocation,
            "number_of_positions": self.number_of_positions,
            "tickers": self.tickers,
        }

    @classmethod
    def from_dynamodb_item(cls, item: dict[str, Any]) -> "SyntheticPortfolioSnapshot":
        """Create SyntheticPortfolioSnapshot from DynamoDB item."""
        return cls(
            # Primary identifiers
            synthetic_portfolio_id=item["synthetic_portfolio_id"],
            portfolio_id=item["portfolio_id"],
            trading_date=datetime.fromisoformat(item["trading_date"]),
            # Portfolio metadata
            user_id=item["user_id"],
            creation_method=item["creation_method"],
            description=item["description"],
            strategy_rationale=item.get("strategy_rationale"),
            # Portfolio composition - clean dict field, handle legacy field name
            target_position_weights=cls._clean_dynamodb_types(
                item.get("target_position_weights", item.get("target_allocations", {}))
            ),
            # Performance metrics
            daily_return=float(item.get("daily_return", 0.0)),
            cumulative_return=float(item.get("cumulative_return", 0.0)),
            volatility=float(item.get("volatility", 0.0)),
            # Timestamps
            created_date=datetime.fromisoformat(
                item.get("created_date", datetime.now(UTC).isoformat())
            ),
            last_updated=datetime.fromisoformat(
                item.get("last_updated", datetime.now(UTC).isoformat())
            ),
        )

    @staticmethod
    def _clean_dynamodb_types(obj):
        """Clean DynamoDB type descriptors from lists and dicts only."""
        if isinstance(obj, dict):
            # Check if this is a DynamoDB type descriptor
            if len(obj) == 1 and next(iter(obj.keys())) in ["S", "N", "M", "L"]:
                type_key = next(iter(obj.keys()))
                value = obj[type_key]

                if type_key == "N":
                    return float(value)
                if type_key == "S":
                    return str(value)
                if type_key == "M":
                    return SyntheticPortfolioSnapshot._clean_dynamodb_types(value)
                if type_key == "L":
                    return [
                        SyntheticPortfolioSnapshot._clean_dynamodb_types(item)
                        for item in value
                    ]
            else:
                return {
                    k: SyntheticPortfolioSnapshot._clean_dynamodb_types(v)
                    for k, v in obj.items()
                }
        elif isinstance(obj, list):
            return [SyntheticPortfolioSnapshot._clean_dynamodb_types(v) for v in obj]

        return obj
