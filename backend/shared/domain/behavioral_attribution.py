"""
Lightweight Behavioral Attribution domain models for AWS Lambda functions.

Optimized versions with minimal dependencies and DynamoDB compatibility.
"""

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, validator

# Constants for Lambda environment
MIN_TRANSACTIONS_FOR_ANALYSIS = 5
SKILL_SCORE_MIN = 0.0
SKILL_SCORE_MAX = 1.0
SUCCESS_RATE_TOLERANCE = 0.01
SKILL_SCORE_TOLERANCE = 0.1


class BuyingMetrics(BaseModel):
    """Lightweight buying behavior metrics for Lambda functions."""

    # Core metrics
    avg_entry_timing_score: float = Field(ge=-1.0, le=1.0)
    price_execution_quality: float = Field(ge=0.0, le=1.0)
    entry_success_rate: float = Field(ge=0.0, le=1.0)
    avg_days_to_profitability: float = Field(ge=0.0)

    # Trend indicators
    timing_score_trend: float
    execution_quality_trend: float
    success_rate_trend: float

    # Detailed metrics
    total_entries: int = Field(ge=0)
    profitable_entries: int = Field(ge=0)
    avg_entry_slippage: float

    @property
    def entry_skill_score(self) -> float:
        """Overall entry skill score (0-1)."""
        normalized_timing = (self.avg_entry_timing_score + 1.0) / 2.0
        return (
            normalized_timing * 0.4
            + self.price_execution_quality * 0.3
            + self.entry_success_rate * 0.3
        )

    def to_dynamodb_item(self) -> dict[str, Any]:
        """Convert to DynamoDB item format."""
        return {
            "avg_entry_timing_score": self.avg_entry_timing_score,
            "price_execution_quality": self.price_execution_quality,
            "entry_success_rate": self.entry_success_rate,
            "avg_days_to_profitability": self.avg_days_to_profitability,
            "timing_score_trend": self.timing_score_trend,
            "execution_quality_trend": self.execution_quality_trend,
            "success_rate_trend": self.success_rate_trend,
            "total_entries": self.total_entries,
            "profitable_entries": self.profitable_entries,
            "avg_entry_slippage": self.avg_entry_slippage,
            "entry_skill_score": self.entry_skill_score,
        }

    @classmethod
    def from_dynamodb_item(cls, item: dict[str, Any]) -> "BuyingMetrics":
        """Create BuyingMetrics from DynamoDB item."""
        return cls(
            avg_entry_timing_score=float(item["avg_entry_timing_score"]),
            price_execution_quality=float(item["price_execution_quality"]),
            entry_success_rate=float(item["entry_success_rate"]),
            avg_days_to_profitability=float(item["avg_days_to_profitability"]),
            timing_score_trend=float(item["timing_score_trend"]),
            execution_quality_trend=float(item["execution_quality_trend"]),
            success_rate_trend=float(item["success_rate_trend"]),
            total_entries=int(item["total_entries"]),
            profitable_entries=int(item["profitable_entries"]),
            avg_entry_slippage=float(item["avg_entry_slippage"]),
        )


class SizingMetrics(BaseModel):
    """Lightweight sizing behavior metrics for Lambda functions."""

    # Core metrics
    sizing_efficiency_score: float = Field(ge=0.0, le=1.0)
    concentration_risk_score: float = Field(ge=0.0, le=1.0)
    diversification_effectiveness: float = Field(ge=0.0, le=1.0)
    size_timing_correlation: float = Field(ge=-1.0, le=1.0)

    # Trend indicators
    efficiency_trend: float
    concentration_trend: float
    diversification_trend: float

    # Detailed metrics
    avg_position_size: float = Field(ge=0.0, le=1.0)
    largest_position_size: float = Field(ge=0.0, le=1.0)
    position_size_volatility: float = Field(ge=0.0)
    kelly_criterion_adherence: float = Field(ge=0.0, le=1.0)

    @property
    def sizing_skill_score(self) -> float:
        """Overall sizing skill score (0-1)."""
        return (
            self.sizing_efficiency_score * 0.4
            + self.concentration_risk_score * 0.3
            + self.diversification_effectiveness * 0.3
        )

    def to_dynamodb_item(self) -> dict[str, Any]:
        """Convert to DynamoDB item format."""
        return {
            "sizing_efficiency_score": self.sizing_efficiency_score,
            "concentration_risk_score": self.concentration_risk_score,
            "diversification_effectiveness": self.diversification_effectiveness,
            "size_timing_correlation": self.size_timing_correlation,
            "efficiency_trend": self.efficiency_trend,
            "concentration_trend": self.concentration_trend,
            "diversification_trend": self.diversification_trend,
            "avg_position_size": self.avg_position_size,
            "largest_position_size": self.largest_position_size,
            "position_size_volatility": self.position_size_volatility,
            "kelly_criterion_adherence": self.kelly_criterion_adherence,
            "sizing_skill_score": self.sizing_skill_score,
        }

    @classmethod
    def from_dynamodb_item(cls, item: dict[str, Any]) -> "SizingMetrics":
        """Create SizingMetrics from DynamoDB item."""
        return cls(
            sizing_efficiency_score=float(item["sizing_efficiency_score"]),
            concentration_risk_score=float(item["concentration_risk_score"]),
            diversification_effectiveness=float(item["diversification_effectiveness"]),
            size_timing_correlation=float(item["size_timing_correlation"]),
            efficiency_trend=float(item["efficiency_trend"]),
            concentration_trend=float(item["concentration_trend"]),
            diversification_trend=float(item["diversification_trend"]),
            avg_position_size=float(item["avg_position_size"]),
            largest_position_size=float(item["largest_position_size"]),
            position_size_volatility=float(item["position_size_volatility"]),
            kelly_criterion_adherence=float(item["kelly_criterion_adherence"]),
        )


class SellingMetrics(BaseModel):
    """Lightweight selling behavior metrics for Lambda functions."""

    # Core metrics
    exit_timing_score: float = Field(ge=-1.0, le=1.0)
    profit_realization_efficiency: float = Field(ge=0.0, le=1.0)
    loss_cutting_effectiveness: float = Field(ge=0.0, le=1.0)
    holding_period_optimization: float = Field(ge=0.0, le=1.0)

    # Trend indicators
    timing_score_trend: float
    profit_realization_trend: float
    loss_cutting_trend: float

    # Detailed metrics
    total_exits: int = Field(ge=0)
    profitable_exits: int = Field(ge=0)
    avg_holding_period: float = Field(ge=0.0)
    avg_exit_slippage: float
    win_loss_ratio: float = Field(ge=0.0)

    @property
    def exit_skill_score(self) -> float:
        """Overall exit skill score (0-1)."""
        normalized_timing = (-self.exit_timing_score + 1.0) / 2.0
        return (
            normalized_timing * 0.3
            + self.profit_realization_efficiency * 0.35
            + self.loss_cutting_effectiveness * 0.35
        )

    def to_dynamodb_item(self) -> dict[str, Any]:
        """Convert to DynamoDB item format."""
        return {
            "exit_timing_score": self.exit_timing_score,
            "profit_realization_efficiency": self.profit_realization_efficiency,
            "loss_cutting_effectiveness": self.loss_cutting_effectiveness,
            "holding_period_optimization": self.holding_period_optimization,
            "timing_score_trend": self.timing_score_trend,
            "profit_realization_trend": self.profit_realization_trend,
            "loss_cutting_trend": self.loss_cutting_trend,
            "total_exits": self.total_exits,
            "profitable_exits": self.profitable_exits,
            "avg_holding_period": self.avg_holding_period,
            "avg_exit_slippage": self.avg_exit_slippage,
            "win_loss_ratio": self.win_loss_ratio,
            "exit_skill_score": self.exit_skill_score,
        }

    @classmethod
    def from_dynamodb_item(cls, item: dict[str, Any]) -> "SellingMetrics":
        """Create SellingMetrics from DynamoDB item."""
        return cls(
            exit_timing_score=float(item["exit_timing_score"]),
            profit_realization_efficiency=float(item["profit_realization_efficiency"]),
            loss_cutting_effectiveness=float(item["loss_cutting_effectiveness"]),
            holding_period_optimization=float(item["holding_period_optimization"]),
            timing_score_trend=float(item["timing_score_trend"]),
            profit_realization_trend=float(item["profit_realization_trend"]),
            loss_cutting_trend=float(item["loss_cutting_trend"]),
            total_exits=int(item["total_exits"]),
            profitable_exits=int(item["profitable_exits"]),
            avg_holding_period=float(item["avg_holding_period"]),
            avg_exit_slippage=float(item["avg_exit_slippage"]),
            win_loss_ratio=float(item["win_loss_ratio"]),
        )


class BehavioralAttribution(BaseModel):
    """Lightweight behavioral attribution model for Lambda functions."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    portfolio_id: str
    analysis_date: datetime = Field(
        default_factory=lambda: datetime.now(UTC).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    )
    analysis_period: Literal["1D", "1W", "1M", "3M", "6M", "1Y"] = "1M"

    # Behavioral metrics
    buying_performance: BuyingMetrics
    sizing_performance: SizingMetrics
    selling_performance: SellingMetrics

    # Overall scores
    overall_skill_score: float = Field(ge=0.0, le=1.0)
    dominant_behavior: Literal["buying", "sizing", "selling"]
    skill_trend: Literal["improving", "declining", "stable"] = "stable"

    # Attribution breakdown
    buying_attribution: float
    sizing_attribution: float
    selling_attribution: float

    @property
    def total_attribution(self) -> float:
        """Total behavioral attribution."""
        return (
            self.buying_attribution + self.sizing_attribution + self.selling_attribution
        )

    @validator("analysis_date")
    def validate_analysis_date(self, v: datetime) -> datetime:
        """Normalize analysis date."""
        if v.tzinfo is None:
            v = v.replace(tzinfo=UTC)
        return v.replace(hour=0, minute=0, second=0, microsecond=0)

    def to_dynamodb_item(self) -> dict[str, Any]:
        """Convert to DynamoDB item format."""
        return {
            "id": self.id,
            "portfolio_id": self.portfolio_id,
            "analysis_date": self.analysis_date.isoformat(),
            "analysis_period": self.analysis_period,
            "buying_performance": self.buying_performance.to_dynamodb_item(),
            "sizing_performance": self.sizing_performance.to_dynamodb_item(),
            "selling_performance": self.selling_performance.to_dynamodb_item(),
            "overall_skill_score": self.overall_skill_score,
            "dominant_behavior": self.dominant_behavior,
            "skill_trend": self.skill_trend,
            "buying_attribution": self.buying_attribution,
            "sizing_attribution": self.sizing_attribution,
            "selling_attribution": self.selling_attribution,
            "total_attribution": self.total_attribution,
        }

    @classmethod
    def from_dynamodb_item(cls, item: dict[str, Any]) -> "BehavioralAttribution":
        """Create BehavioralAttribution from DynamoDB item."""
        return cls(
            id=item["id"],
            portfolio_id=item["portfolio_id"],
            analysis_date=datetime.fromisoformat(item["analysis_date"]),
            analysis_period=item["analysis_period"],
            buying_performance=BuyingMetrics.from_dynamodb_item(
                item["buying_performance"]
            ),
            sizing_performance=SizingMetrics.from_dynamodb_item(
                item["sizing_performance"]
            ),
            selling_performance=SellingMetrics.from_dynamodb_item(
                item["selling_performance"]
            ),
            overall_skill_score=float(item["overall_skill_score"]),
            dominant_behavior=item["dominant_behavior"],
            skill_trend=item["skill_trend"],
            buying_attribution=float(item["buying_attribution"]),
            sizing_attribution=float(item["sizing_attribution"]),
            selling_attribution=float(item["selling_attribution"]),
        )


class BehavioralAttributionTimeSeries(BaseModel):
    """Lightweight time-series container for behavioral attribution."""

    portfolio_id: str
    user_id: str
    daily_attributions: list[BehavioralAttribution] = Field(default_factory=list)

    def add_daily_attribution(self, attribution: BehavioralAttribution) -> None:
        """Add attribution with validation."""
        if attribution.portfolio_id != self.portfolio_id:
            msg = "Portfolio ID mismatch"
            raise ValueError(msg)

        if (
            self.daily_attributions
            and attribution.analysis_date <= self.daily_attributions[-1].analysis_date
        ):
            msg = "Attribution must be chronologically after last one"
            raise ValueError(msg)

        self.daily_attributions.append(attribution)

    def get_latest_attribution(self) -> BehavioralAttribution | None:
        """Get most recent attribution."""
        return self.daily_attributions[-1] if self.daily_attributions else None

    def to_dynamodb_item(self) -> dict[str, Any]:
        """Convert to DynamoDB item format."""
        return {
            "portfolio_id": self.portfolio_id,
            "user_id": self.user_id,
            "daily_attributions": [
                attr.to_dynamodb_item() for attr in self.daily_attributions
            ],
            "length": len(self.daily_attributions),
        }

    @classmethod
    def from_dynamodb_item(
        cls, item: dict[str, Any]
    ) -> "BehavioralAttributionTimeSeries":
        """Create BehavioralAttributionTimeSeries from DynamoDB item."""
        attributions = [
            BehavioralAttribution.from_dynamodb_item(attr_data)
            for attr_data in item.get("daily_attributions", [])
        ]

        return cls(
            portfolio_id=item["portfolio_id"],
            user_id=item["user_id"],
            daily_attributions=attributions,
        )
