"""
Lightweight Portfolio domain models for AWS Lambda functions.

Optimized versions of portfolio models with minimal dependencies and DynamoDB compatibility.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, validator

from backend.shared.domain.value_objects import TransactionType

# Constants for Lambda environment
ROUNDING_TOLERANCE = 0.01
ZERO_THRESHOLD = 1e-10
MIN_POSITIONS_FOR_METRICS = 2
CONTRIBUTION_BOUNDS_MIN = -1000.0
CONTRIBUTION_BOUNDS_MAX = 1000.0


class Transaction(BaseModel):
    """Lightweight Transaction model for Lambda functions."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    portfolio_id: str
    type: TransactionType
    ticker: str
    shares: float = Field(gt=0)
    price: float = Field(gt=0)
    timestamp: datetime
    notes: str | None = None

    @property
    def market_value(self) -> float:
        """Market value based on shares and price."""
        return self.shares * self.price

    @validator("timestamp")
    def validate_timestamp(self, v: datetime) -> datetime:
        """Ensure datetime has timezone info."""
        if v.tzinfo is None:
            return v.replace(tzinfo=UTC)
        return v

    def to_dynamodb_item(self) -> dict[str, Any]:
        """Convert to DynamoDB item format."""
        # Use placeholder for empty tickers (cash transactions) to satisfy DynamoDB GSI constraints
        ticker_for_index = self.ticker if self.ticker.strip() else "CASH"

        return {
            "id": self.id,
            "user_id": self.user_id,
            "ticker_timestamp": f"{ticker_for_index}#{self.timestamp.isoformat()}",
            "portfolio_id": self.portfolio_id,
            "type": self.type.value,
            "ticker": self.ticker,  # Keep original ticker (can be empty)
            "shares": self.shares,
            "price": self.price,
            "timestamp": self.timestamp.isoformat(),
            "notes": self.notes,
            "market_value": self.market_value,
        }

    @classmethod
    def from_dynamodb_item(cls, item: dict[str, Any]) -> "Transaction":
        """Create Transaction from DynamoDB item."""
        return cls(
            id=item["id"],
            user_id=item["user_id"],
            portfolio_id=item["portfolio_id"],
            type=TransactionType(item.get("type", item.get("transaction_type"))),
            ticker=item["ticker"],
            shares=float(item["shares"]),
            price=float(item["price"]),
            timestamp=datetime.fromisoformat(item["timestamp"]),
            notes=item.get("notes"),
        )


class Position(BaseModel):
    """Complete Position model for Lambda functions with all fields from the original model."""

    ticker: str
    shares: float = Field(ge=0.0)
    avg_cost: float = Field(ge=0.0)
    total_invested: float = Field(ge=0.0)
    current_price: float = Field(default=0.0, ge=0.0)
    trading_date: datetime = Field(
        default_factory=lambda: datetime.now(UTC).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    )

    # Gain/Loss tracking (non-negative components at position level)
    realized_gains: float = Field(default=0.0, ge=0.0)
    realized_losses: float = Field(default=0.0, ge=0.0)
    unrealized_gains: float = Field(default=0.0, ge=0.0)
    unrealized_losses: float = Field(default=0.0, ge=0.0)

    # Performance tracking (consolidated from PositionHistory)
    daily_return: float = Field(default=0.0)
    cumulative_return: float = Field(default=0.0)

    # Active weight metrics for institutional-grade analytics
    position_weight: float = Field(default=0.0, ge=0.0, le=1.0)
    benchmark_weight: float = Field(default=0.0, ge=0.0, le=1.0)
    active_return_contribution: float = Field(default=0.0)
    active_risk_contribution: float = Field(default=0.0)

    # Link to synthetic portfolio for benchmark comparison
    synthetic_portfolio_id: str | None = Field(default=None)

    # Track the last date this position had shares > 0
    last_holding_date: datetime | None = Field(default=None)

    @property
    def market_value(self) -> float:
        """Current market value."""
        return self.shares * self.current_price

    @property
    def realized_gain_loss(self) -> float:
        """Net realized P/L."""
        return self.realized_gains - self.realized_losses

    @property
    def unrealized_gain_loss(self) -> float:
        """Net unrealized P/L."""
        return self.unrealized_gains - self.unrealized_losses

    @property
    def active_weight(self) -> float:
        """Active weight vs benchmark."""
        return self.position_weight - self.benchmark_weight

    @property
    def is_overweight(self) -> bool:
        """Check if position is overweight relative to benchmark."""
        return self.position_weight > self.benchmark_weight

    @property
    def is_underweight(self) -> bool:
        """Check if position is underweight relative to benchmark."""
        return self.position_weight < self.benchmark_weight

    @validator("trading_date")
    def validate_trading_date(self, v: datetime) -> datetime:
        """Normalize trading date."""
        if v.tzinfo is None:
            v = v.replace(tzinfo=UTC)
        return v.replace(hour=0, minute=0, second=0, microsecond=0)

    @validator("last_holding_date")
    def validate_last_holding_date(self, v: datetime | None) -> datetime | None:
        """Normalize last holding date if provided."""
        if v is None:
            return v
        if v.tzinfo is None:
            v = v.replace(tzinfo=UTC)
        return v.replace(hour=0, minute=0, second=0, microsecond=0)

    @validator("position_weight", "benchmark_weight")
    def validate_weights(self, v: float) -> float:
        """Validate that weights are within valid range [0.0, 1.0]."""
        if v < 0.0 or v > 1.0:
            msg = "Weights must be between 0.0 and 1.0"
            raise ValueError(msg)
        return v

    @validator("active_return_contribution", "active_risk_contribution")
    def validate_active_contributions(self, v: float) -> float:
        """Validate active contribution values are finite."""
        if not (CONTRIBUTION_BOUNDS_MIN <= v <= CONTRIBUTION_BOUNDS_MAX):
            msg = "Active contribution values must be within reasonable bounds"
            raise ValueError(msg)
        return v

    def to_dynamodb_item(self) -> dict[str, Any]:
        """Convert to DynamoDB item format."""
        return {
            "ticker": self.ticker,
            "shares": self.shares,
            "avg_cost": self.avg_cost,
            "total_invested": self.total_invested,
            "current_price": self.current_price,
            "trading_date": self.trading_date.strftime(
                "%Y-%m-%d"
            ),  # Use date format, not datetime
            "last_holding_date": self.last_holding_date.strftime("%Y-%m-%d")
            if self.last_holding_date
            else None,
            "realized_gains": self.realized_gains,
            "realized_losses": self.realized_losses,
            "unrealized_gains": self.unrealized_gains,
            "unrealized_losses": self.unrealized_losses,
            "daily_return": self.daily_return,
            "cumulative_return": self.cumulative_return,
            "position_weight": self.position_weight,
            "benchmark_weight": self.benchmark_weight,
            "active_return_contribution": self.active_return_contribution,
            "active_risk_contribution": self.active_risk_contribution,
            "synthetic_portfolio_id": self.synthetic_portfolio_id,
            "market_value": self.market_value,
            "active_weight": self.active_weight,
            "realized_gain_loss": self.realized_gain_loss,
            "unrealized_gain_loss": self.unrealized_gain_loss,
            "is_overweight": self.is_overweight,
            "is_underweight": self.is_underweight,
        }

    @classmethod
    def from_dynamodb_item(cls, item: dict[str, Any]) -> "Position":
        """Create Position from DynamoDB item."""
        return cls(
            ticker=item["ticker"],
            shares=float(item["shares"]),
            avg_cost=float(item["avg_cost"]),
            total_invested=float(item["total_invested"]),
            current_price=float(item.get("current_price", 0.0)),
            trading_date=datetime.fromisoformat(item["trading_date"]),
            last_holding_date=datetime.fromisoformat(item["last_holding_date"])
            if item.get("last_holding_date")
            else None,
            realized_gains=float(item.get("realized_gains", 0.0)),
            realized_losses=float(item.get("realized_losses", 0.0)),
            unrealized_gains=float(item.get("unrealized_gains", 0.0)),
            unrealized_losses=float(item.get("unrealized_losses", 0.0)),
            daily_return=float(item.get("daily_return", 0.0)),
            cumulative_return=float(item.get("cumulative_return", 0.0)),
            position_weight=float(item.get("position_weight", 0.0)),
            benchmark_weight=float(item.get("benchmark_weight", 0.0)),
            active_return_contribution=float(
                item.get("active_return_contribution", 0.0)
            ),
            active_risk_contribution=float(item.get("active_risk_contribution", 0.0)),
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
                    return Position._clean_dynamodb_types(value)
                if type_key == "L":
                    return [Position._clean_dynamodb_types(item) for item in value]
            else:
                return {k: Position._clean_dynamodb_types(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [Position._clean_dynamodb_types(v) for v in obj]

        return obj


class Portfolio(BaseModel):
    """
    Portfolio model for Lambda functions with comprehensive portfolio-level analytics.

    This model represents a portfolio snapshot at a specific trading date with:
    - Portfolio composition and cash balance
    - Performance metrics (returns, gains/losses)
    - Active weight analytics vs benchmark
    - Risk metrics (tracking error, information ratio)
    """

    # Primary keys for DynamoDB
    portfolio_id: str = Field(..., description="Portfolio identifier (partition key)")
    trading_date: datetime = Field(
        default_factory=lambda: datetime.now(UTC).replace(
            hour=0, minute=0, second=0, microsecond=0
        ),
        description="Trading date for this snapshot (sort key)",
    )

    # Portfolio metadata
    user_id: str
    name: str
    description: str | None = None

    # Portfolio composition (not stored in DynamoDB - computed from Position snapshots)
    positions: dict[str, Position] = Field(default_factory=dict, exclude=True)

    # Portfolio composition summary (stored in DynamoDB for quick access)
    tickers: list[str] = Field(
        default_factory=list, description="List of all tickers in portfolio"
    )
    position_weights: dict[str, float] = Field(
        default_factory=dict, description="Position weights {ticker: weight}"
    )
    position_active_weights: dict[str, float] = Field(
        default_factory=dict, description="Active weights {ticker: active_weight}"
    )

    # Portfolio-level financial metrics
    cash_balance: float = Field(default=0.0, ge=0.0)
    total_market_value: float = Field(default=0.0, ge=0.0)
    total_invested: float = Field(default=0.0, ge=0.0)

    # Portfolio-level gain/loss tracking
    realized_gains: float = Field(default=0.0, ge=0.0)
    realized_losses: float = Field(default=0.0, ge=0.0)
    unrealized_gains: float = Field(default=0.0, ge=0.0)
    unrealized_losses: float = Field(default=0.0, ge=0.0)

    # Portfolio-level performance metrics
    daily_return: float = Field(default=0.0)
    cumulative_return: float = Field(default=0.0)

    # Active weight analytics
    synthetic_portfolio_id: str | None = Field(
        default=None, description="Benchmark/synthetic portfolio ID"
    )
    active_weight: float = Field(default=0.0)
    tracking_error: float = Field(default=0.0, ge=0.0)
    information_ratio: float = Field(default=0.0)
    active_cumulative_return: float = Field(
        default=0.0,
        description="Portfolio cumulative return minus benchmark cumulative return",
    )

    # Overweight position metrics (active_weight >= 0)
    overweight_total_market_value: float = Field(default=0.0, ge=0.0)
    overweight_realized_gains: float = Field(default=0.0, ge=0.0)
    overweight_realized_losses: float = Field(default=0.0, ge=0.0)
    overweight_unrealized_gains: float = Field(default=0.0, ge=0.0)
    overweight_unrealized_losses: float = Field(default=0.0, ge=0.0)
    overweight_daily_return: float = Field(default=0.0)
    overweight_cumulative_return: float = Field(default=0.0)

    # Underweight position metrics (active_weight < 0)
    underweight_total_market_value: float = Field(default=0.0, ge=0.0)
    underweight_realized_gains: float = Field(default=0.0, ge=0.0)
    underweight_realized_losses: float = Field(default=0.0, ge=0.0)
    underweight_unrealized_gains: float = Field(default=0.0, ge=0.0)
    underweight_unrealized_losses: float = Field(default=0.0, ge=0.0)
    underweight_daily_return: float = Field(default=0.0)
    underweight_cumulative_return: float = Field(default=0.0)

    # Metadata
    last_updated: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @property
    def realized_gain_loss(self) -> float:
        """Net realized P/L."""
        return self.realized_gains - self.realized_losses

    @property
    def unrealized_gain_loss(self) -> float:
        """Net unrealized P/L."""
        return self.unrealized_gains - self.unrealized_losses

    @property
    def total_gain_loss(self) -> float:
        """Total P/L (realized + unrealized)."""
        return self.realized_gain_loss + self.unrealized_gain_loss

    @property
    def positions_market_value(self) -> float:
        """Market value of positions only (excluding cash)."""
        return sum(pos.market_value for pos in self.positions.values())

    @property
    def positions_invested(self) -> float:
        """Total amount invested in positions."""
        return sum(pos.total_invested for pos in self.positions.values())

    @property
    def number_of_positions(self) -> int:
        """Number of positions in the portfolio."""
        return len(self.tickers)

    def compute_from_positions(self) -> None:
        """
        Compute portfolio-level metrics from position data.

        This method aggregates position-level data to portfolio-level metrics,
        including separate calculations for overweight and underweight positions.
        Should be called after positions are loaded.
        """
        if not self.positions:
            return

        # Aggregate financial metrics
        self.total_invested = self.positions_invested
        self.total_market_value = self.positions_market_value + self.cash_balance

        # Aggregate gain/loss
        self.realized_gains = sum(pos.realized_gains for pos in self.positions.values())
        self.realized_losses = sum(
            pos.realized_losses for pos in self.positions.values()
        )
        self.unrealized_gains = sum(
            pos.unrealized_gains for pos in self.positions.values()
        )
        self.unrealized_losses = sum(
            pos.unrealized_losses for pos in self.positions.values()
        )

        # Aggregate active metrics (this is position-level contribution, not the same as portfolio active cumulative return)
        # Note: active_cumulative_return is calculated separately in portfolio pipeline vs benchmark

        # Calculate active weight (sum of position active weights - can be positive or negative)
        if self.positions:
            self.active_weight = sum(
                pos.active_weight for pos in self.positions.values()
            )

        # Update portfolio composition summary
        self._update_composition_summary()

        # Calculate overweight and underweight metrics
        self._compute_overweight_underweight_metrics()

    def _update_composition_summary(self) -> None:
        """Update tickers, position_weights, and position_active_weights from positions."""
        if not self.positions:
            self.tickers = []
            self.position_weights = {}
            self.position_active_weights = {}
            return

        # Update tickers list
        self.tickers = list(self.positions.keys())

        # Update position weights
        self.position_weights = {
            ticker: pos.position_weight for ticker, pos in self.positions.items()
        }

        # Update active weights
        self.position_active_weights = {
            ticker: pos.active_weight for ticker, pos in self.positions.items()
        }

    def _compute_overweight_underweight_metrics(self) -> None:
        """
        Compute metrics separately for overweight and underweight positions.

        Overweight positions: active_weight >= 0
        Underweight positions: active_weight < 0
        """
        # Initialize metrics
        overweight_positions = []
        underweight_positions = []

        # Separate positions by overweight/underweight status
        for position in self.positions.values():
            active_weight = getattr(position, "active_weight", 0.0)
            if active_weight >= 0:
                overweight_positions.append(position)
            else:
                underweight_positions.append(position)

        # Calculate overweight metrics
        self.overweight_total_market_value = sum(
            pos.shares * pos.current_price for pos in overweight_positions
        )
        self.overweight_realized_gains = sum(
            pos.realized_gains for pos in overweight_positions
        )
        self.overweight_realized_losses = sum(
            pos.realized_losses for pos in overweight_positions
        )
        self.overweight_unrealized_gains = sum(
            pos.unrealized_gains for pos in overweight_positions
        )
        self.overweight_unrealized_losses = sum(
            pos.unrealized_losses for pos in overweight_positions
        )

        # Calculate overweight daily return (weighted by market value)
        if self.overweight_total_market_value > 0:
            overweight_weighted_return = sum(
                (pos.shares * pos.current_price) * getattr(pos, "daily_return", 0.0)
                for pos in overweight_positions
            )
            self.overweight_daily_return = (
                overweight_weighted_return / self.overweight_total_market_value
            )
        else:
            self.overweight_daily_return = 0.0

        # Calculate overweight cumulative return (weighted by market value)
        if self.overweight_total_market_value > 0:
            overweight_weighted_cum_return = sum(
                (pos.shares * pos.current_price)
                * getattr(pos, "cumulative_return", 0.0)
                for pos in overweight_positions
            )
            self.overweight_cumulative_return = (
                overweight_weighted_cum_return / self.overweight_total_market_value
            )
        else:
            self.overweight_cumulative_return = 0.0

        # Calculate underweight metrics
        self.underweight_total_market_value = sum(
            pos.shares * pos.current_price for pos in underweight_positions
        )
        self.underweight_realized_gains = sum(
            pos.realized_gains for pos in underweight_positions
        )
        self.underweight_realized_losses = sum(
            pos.realized_losses for pos in underweight_positions
        )
        self.underweight_unrealized_gains = sum(
            pos.unrealized_gains for pos in underweight_positions
        )
        self.underweight_unrealized_losses = sum(
            pos.unrealized_losses for pos in underweight_positions
        )

        # Calculate underweight daily return (weighted by market value)
        if self.underweight_total_market_value > 0:
            underweight_weighted_return = sum(
                (pos.shares * pos.current_price) * getattr(pos, "daily_return", 0.0)
                for pos in underweight_positions
            )
            self.underweight_daily_return = (
                underweight_weighted_return / self.underweight_total_market_value
            )
        else:
            self.underweight_daily_return = 0.0

        # Calculate underweight cumulative return (weighted by market value)
        if self.underweight_total_market_value > 0:
            underweight_weighted_cum_return = sum(
                (pos.shares * pos.current_price)
                * getattr(pos, "cumulative_return", 0.0)
                for pos in underweight_positions
            )
            self.underweight_cumulative_return = (
                underweight_weighted_cum_return / self.underweight_total_market_value
            )
        else:
            self.underweight_cumulative_return = 0.0

    @validator("trading_date")
    def validate_trading_date(self, v: datetime) -> datetime:
        """Normalize trading date."""
        if v.tzinfo is None:
            v = v.replace(tzinfo=UTC)
        return v.replace(hour=0, minute=0, second=0, microsecond=0)

    def to_dynamodb_item(self) -> dict[str, Any]:
        """Convert to DynamoDB item format for portfolio snapshots."""
        return {
            # Primary keys
            "portfolio_id": self.portfolio_id,
            "trading_date": self.trading_date.strftime(
                "%Y-%m-%d"
            ),  # Use date format, not datetime
            # Portfolio metadata
            "user_id": self.user_id,
            "name": self.name,
            "description": self.description,
            # Financial metrics
            "cash_balance": self.cash_balance,
            "total_market_value": self.total_market_value,
            "total_invested": self.total_invested,
            # Gain/loss tracking
            "realized_gains": self.realized_gains,
            "realized_losses": self.realized_losses,
            "unrealized_gains": self.unrealized_gains,
            "unrealized_losses": self.unrealized_losses,
            "realized_gain_loss": self.realized_gain_loss,
            "unrealized_gain_loss": self.unrealized_gain_loss,
            "total_gain_loss": self.total_gain_loss,
            # Performance metrics
            "daily_return": self.daily_return,
            "cumulative_return": self.cumulative_return,
            # Active weight analytics
            "synthetic_portfolio_id": self.synthetic_portfolio_id,
            "active_weight": self.active_weight,
            "tracking_error": self.tracking_error,
            "information_ratio": self.information_ratio,
            "active_cumulative_return": self.active_cumulative_return,
            # Overweight position metrics
            "overweight_total_market_value": self.overweight_total_market_value,
            "overweight_realized_gains": self.overweight_realized_gains,
            "overweight_realized_losses": self.overweight_realized_losses,
            "overweight_unrealized_gains": self.overweight_unrealized_gains,
            "overweight_unrealized_losses": self.overweight_unrealized_losses,
            "overweight_daily_return": self.overweight_daily_return,
            "overweight_cumulative_return": self.overweight_cumulative_return,
            # Underweight position metrics
            "underweight_total_market_value": self.underweight_total_market_value,
            "underweight_realized_gains": self.underweight_realized_gains,
            "underweight_realized_losses": self.underweight_realized_losses,
            "underweight_unrealized_gains": self.underweight_unrealized_gains,
            "underweight_unrealized_losses": self.underweight_unrealized_losses,
            "underweight_daily_return": self.underweight_daily_return,
            "underweight_cumulative_return": self.underweight_cumulative_return,
            # Portfolio composition summary
            "tickers": self.tickers,
            "position_weights": self.position_weights,
            "position_active_weights": self.position_active_weights,
            "number_of_positions": self.number_of_positions,
            # Metadata
            "last_updated": self.last_updated.isoformat(),  # Keep datetime for last_updated
        }

    @classmethod
    def from_dynamodb_item(cls, item: dict[str, Any]) -> "Portfolio":
        """Create Portfolio from DynamoDB item."""
        return cls(
            # Primary keys
            portfolio_id=item["portfolio_id"],
            trading_date=datetime.fromisoformat(item["trading_date"]),
            # Portfolio metadata
            user_id=item["user_id"],
            name=item["name"],
            description=item.get("description"),
            # Financial metrics
            cash_balance=float(item.get("cash_balance", 0.0)),
            total_market_value=float(item.get("total_market_value", 0.0)),
            total_invested=float(item.get("total_invested", 0.0)),
            # Gain/loss tracking
            realized_gains=float(item.get("realized_gains", 0.0)),
            realized_losses=float(item.get("realized_losses", 0.0)),
            unrealized_gains=float(item.get("unrealized_gains", 0.0)),
            unrealized_losses=float(item.get("unrealized_losses", 0.0)),
            # Performance metrics
            daily_return=float(item.get("daily_return", 0.0)),
            cumulative_return=float(item.get("cumulative_return", 0.0)),
            # Active weight analytics
            synthetic_portfolio_id=item.get("synthetic_portfolio_id"),
            active_weight=float(item.get("active_weight", 0.0)),
            tracking_error=float(item.get("tracking_error", 0.0)),
            information_ratio=float(item.get("information_ratio", 0.0)),
            active_cumulative_return=float(
                item.get("active_cumulative_return", item.get("active_return", 0.0))
            ),  # Backward compatibility
            # Overweight position metrics
            overweight_total_market_value=float(
                item.get("overweight_total_market_value", 0.0)
            ),
            overweight_realized_gains=float(item.get("overweight_realized_gains", 0.0)),
            overweight_realized_losses=float(
                item.get("overweight_realized_losses", 0.0)
            ),
            overweight_unrealized_gains=float(
                item.get("overweight_unrealized_gains", 0.0)
            ),
            overweight_unrealized_losses=float(
                item.get("overweight_unrealized_losses", 0.0)
            ),
            overweight_daily_return=float(item.get("overweight_daily_return", 0.0)),
            overweight_cumulative_return=float(
                item.get("overweight_cumulative_return", 0.0)
            ),
            # Underweight position metrics
            underweight_total_market_value=float(
                item.get("underweight_total_market_value", 0.0)
            ),
            underweight_realized_gains=float(
                item.get("underweight_realized_gains", 0.0)
            ),
            underweight_realized_losses=float(
                item.get("underweight_realized_losses", 0.0)
            ),
            underweight_unrealized_gains=float(
                item.get("underweight_unrealized_gains", 0.0)
            ),
            underweight_unrealized_losses=float(
                item.get("underweight_unrealized_losses", 0.0)
            ),
            underweight_daily_return=float(item.get("underweight_daily_return", 0.0)),
            underweight_cumulative_return=float(
                item.get("underweight_cumulative_return", 0.0)
            ),
            # Portfolio composition summary - clean list and dict fields
            tickers=cls._clean_dynamodb_types(item.get("tickers", [])),
            position_weights=cls._clean_dynamodb_types(
                item.get("position_weights", {})
            ),
            position_active_weights=cls._clean_dynamodb_types(
                item.get("position_active_weights", {})
            ),
            # Metadata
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
                    return Portfolio._clean_dynamodb_types(value)
                if type_key == "L":
                    return [Portfolio._clean_dynamodb_types(item) for item in value]
            else:
                return {k: Portfolio._clean_dynamodb_types(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [Portfolio._clean_dynamodb_types(v) for v in obj]

        return obj
