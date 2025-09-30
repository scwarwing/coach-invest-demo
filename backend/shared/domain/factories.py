"""
Factory methods for creating Lambda-compatible domain models.

Provides factory functions for creating domain models from various data sources
including DynamoDB items, API responses, and raw dictionaries.
"""

from datetime import UTC, datetime
from typing import Any

from backend.shared.domain.behavioral_attribution import (
    BehavioralAttribution,
    BuyingMetrics,
    SellingMetrics,
    SizingMetrics,
)
from backend.shared.domain.portfolio import Portfolio, Position, Transaction
from backend.shared.domain.value_objects import TransactionType


class PortfolioFactory:
    """Factory for creating Portfolio-related models."""

    @staticmethod
    def create_position_from_transaction_data(
        ticker: str,
        transactions: list[dict[str, Any]],
        current_price: float = 0.0,
        trading_date: datetime | None = None,
    ) -> Position:
        """
        Create Position from transaction data.

        Args:
            ticker: Stock ticker
            transactions: List of transaction dictionaries
            current_price: Current market price
            trading_date: Trading date for the position

        Returns:
            Position instance
        """
        if not transactions:
            return Position(
                ticker=ticker,
                shares=0.0,
                avg_cost=0.0,
                total_invested=0.0,
                current_price=current_price,
                trading_date=trading_date or datetime.now(UTC),
            )

        total_shares = 0.0
        total_invested = 0.0
        realized_gains = 0.0
        realized_losses = 0.0

        for txn in transactions:
            txn_type = txn.get("type", "")
            shares = float(txn.get("shares", 0))
            price = float(txn.get("price", 0))

            if txn_type in ["buy", "BUY"]:
                total_shares += shares
                total_invested += shares * price
            elif txn_type in ["sell", "SELL"]:
                total_shares -= shares
                # Calculate realized P/L (simplified)
                if total_shares > 0:
                    avg_cost = total_invested / (total_shares + shares)
                    realized_pnl = shares * (price - avg_cost)
                    if realized_pnl > 0:
                        realized_gains += realized_pnl
                    else:
                        realized_losses += abs(realized_pnl)

        avg_cost = total_invested / total_shares if total_shares > 0 else 0.0

        # Calculate unrealized P/L
        market_value = total_shares * current_price
        unrealized_pnl = market_value - total_invested
        unrealized_gains = max(0, unrealized_pnl)
        unrealized_losses = max(0, -unrealized_pnl)

        return Position(
            ticker=ticker,
            shares=total_shares,
            avg_cost=avg_cost,
            total_invested=total_invested,
            current_price=current_price,
            trading_date=trading_date or datetime.now(UTC),
            realized_gains=realized_gains,
            realized_losses=realized_losses,
            unrealized_gains=unrealized_gains,
            unrealized_losses=unrealized_losses,
        )

    @staticmethod
    def create_portfolio_from_positions_data(
        user_id: str,
        name: str,
        positions_data: list[dict[str, Any]],
        cash_balance: float = 0.0,
        benchmark_id: str | None = None,
    ) -> Portfolio:
        """
        Create Portfolio from positions data.

        Args:
            user_id: User identifier
            name: Portfolio name
            positions_data: List of position dictionaries
            cash_balance: Cash balance
            benchmark_id: Benchmark portfolio ID

        Returns:
            Portfolio instance
        """
        positions = {}

        for pos_data in positions_data:
            if "ticker" in pos_data:
                position = Position(**pos_data)
                positions[position.ticker] = position

        return Portfolio(
            user_id=user_id,
            name=name,
            positions=positions,
            cash_balance=cash_balance,
            benchmark_id=benchmark_id,
        )

    @staticmethod
    def create_empty_portfolio(user_id: str, name: str) -> Portfolio:
        """Create an empty portfolio."""
        return Portfolio(
            user_id=user_id,
            name=name,
            positions={},
            cash_balance=0.0,
        )


class BehavioralAttributionFactory:
    """Factory for creating BehavioralAttribution-related models."""

    @staticmethod
    def create_default_buying_metrics() -> BuyingMetrics:
        """Create default BuyingMetrics with neutral values."""
        return BuyingMetrics(
            avg_entry_timing_score=0.0,
            price_execution_quality=0.5,
            entry_success_rate=0.5,
            avg_days_to_profitability=30.0,
            timing_score_trend=0.0,
            execution_quality_trend=0.0,
            success_rate_trend=0.0,
            total_entries=0,
            profitable_entries=0,
            avg_entry_slippage=0.0,
        )

    @staticmethod
    def create_default_sizing_metrics() -> SizingMetrics:
        """Create default SizingMetrics with neutral values."""
        return SizingMetrics(
            sizing_efficiency_score=0.5,
            concentration_risk_score=0.5,
            diversification_effectiveness=0.5,
            size_timing_correlation=0.0,
            efficiency_trend=0.0,
            concentration_trend=0.0,
            diversification_trend=0.0,
            avg_position_size=0.05,
            largest_position_size=0.1,
            position_size_volatility=0.02,
            kelly_criterion_adherence=0.5,
        )

    @staticmethod
    def create_default_selling_metrics() -> SellingMetrics:
        """Create default SellingMetrics with neutral values."""
        return SellingMetrics(
            exit_timing_score=0.0,
            profit_realization_efficiency=0.5,
            loss_cutting_effectiveness=0.5,
            holding_period_optimization=0.5,
            timing_score_trend=0.0,
            profit_realization_trend=0.0,
            loss_cutting_trend=0.0,
            total_exits=0,
            profitable_exits=0,
            avg_holding_period=30.0,
            avg_exit_slippage=0.0,
            win_loss_ratio=1.0,
        )

    @staticmethod
    def create_behavioral_attribution_from_analysis(
        portfolio_id: str, analysis_data: dict[str, Any], analysis_period: str = "1M"
    ) -> BehavioralAttribution:
        """
        Create BehavioralAttribution from analysis data.

        Args:
            portfolio_id: Portfolio identifier
            analysis_data: Analysis results dictionary
            analysis_period: Analysis period

        Returns:
            BehavioralAttribution instance
        """
        # Extract or create metrics
        buying_data = analysis_data.get("buying", {})
        sizing_data = analysis_data.get("sizing", {})
        selling_data = analysis_data.get("selling", {})

        buying_metrics = (
            BuyingMetrics(**buying_data)
            if buying_data
            else BehavioralAttributionFactory.create_default_buying_metrics()
        )
        sizing_metrics = (
            SizingMetrics(**sizing_data)
            if sizing_data
            else BehavioralAttributionFactory.create_default_sizing_metrics()
        )
        selling_metrics = (
            SellingMetrics(**selling_data)
            if selling_data
            else BehavioralAttributionFactory.create_default_selling_metrics()
        )

        # Calculate overall metrics
        overall_skill_score = (
            buying_metrics.entry_skill_score
            + sizing_metrics.sizing_skill_score
            + selling_metrics.exit_skill_score
        ) / 3.0

        # Determine dominant behavior
        scores = {
            "buying": buying_metrics.entry_skill_score,
            "sizing": sizing_metrics.sizing_skill_score,
            "selling": selling_metrics.exit_skill_score,
        }
        dominant_behavior = max(scores, key=scores.get)

        return BehavioralAttribution(
            portfolio_id=portfolio_id,
            analysis_period=analysis_period,
            buying_performance=buying_metrics,
            sizing_performance=sizing_metrics,
            selling_performance=selling_metrics,
            overall_skill_score=overall_skill_score,
            dominant_behavior=dominant_behavior,
            buying_attribution=analysis_data.get("buying_attribution", 0.0),
            sizing_attribution=analysis_data.get("sizing_attribution", 0.0),
            selling_attribution=analysis_data.get("selling_attribution", 0.0),
        )


class TransactionFactory:
    """Factory for creating Transaction models."""

    @staticmethod
    def create_buy_transaction(
        user_id: str,
        portfolio_id: str,
        ticker: str,
        shares: float,
        price: float,
        timestamp: datetime | None = None,
    ) -> Transaction:
        """Create a buy transaction."""
        return Transaction(
            user_id=user_id,
            portfolio_id=portfolio_id,
            type=TransactionType.BUY,
            ticker=ticker,
            shares=shares,
            price=price,
            timestamp=timestamp or datetime.now(UTC),
        )

    @staticmethod
    def create_sell_transaction(
        user_id: str,
        portfolio_id: str,
        ticker: str,
        shares: float,
        price: float,
        timestamp: datetime | None = None,
    ) -> Transaction:
        """Create a sell transaction."""
        return Transaction(
            user_id=user_id,
            portfolio_id=portfolio_id,
            type=TransactionType.SELL,
            ticker=ticker,
            shares=shares,
            price=price,
            timestamp=timestamp or datetime.now(UTC),
        )

    @staticmethod
    def create_dividend_transaction(
        user_id: str,
        portfolio_id: str,
        ticker: str,
        dividend_per_share: float,
        shares: float,
        timestamp: datetime | None = None,
    ) -> Transaction:
        """Create a dividend transaction."""
        return Transaction(
            user_id=user_id,
            portfolio_id=portfolio_id,
            type=TransactionType.DIVIDEND,
            ticker=ticker,
            shares=shares,
            price=dividend_per_share,
            timestamp=timestamp or datetime.now(UTC),
        )


# Convenience functions for common use cases
def create_sample_portfolio(user_id: str) -> Portfolio:
    """Create a sample portfolio for testing."""
    positions = {
        "AAPL": Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=155.0,
        ),
        "GOOGL": Position(
            ticker="GOOGL",
            shares=50.0,
            avg_cost=2000.0,
            total_invested=100000.0,
            current_price=2100.0,
        ),
    }

    return Portfolio(
        user_id=user_id,
        name="Sample Portfolio",
        positions=positions,
        cash_balance=5000.0,
    )


def create_sample_behavioral_attribution(portfolio_id: str) -> BehavioralAttribution:
    """Create a sample behavioral attribution for testing."""
    return BehavioralAttributionFactory.create_behavioral_attribution_from_analysis(
        portfolio_id=portfolio_id,
        analysis_data={
            "buying": {
                "avg_entry_timing_score": 0.3,
                "price_execution_quality": 0.8,
                "entry_success_rate": 0.65,
                "avg_days_to_profitability": 15.0,
                "timing_score_trend": 0.1,
                "execution_quality_trend": 0.05,
                "success_rate_trend": 0.02,
                "total_entries": 20,
                "profitable_entries": 13,
                "avg_entry_slippage": -0.02,
            },
            "buying_attribution": 0.02,
            "sizing_attribution": 0.05,
            "selling_attribution": 0.01,
        },
    )
