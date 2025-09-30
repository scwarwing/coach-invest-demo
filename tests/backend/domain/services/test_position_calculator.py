"""
Tests for PositionCalculator business logic.

This module tests the position-related calculations and business logic,
ensuring proper separation between data structures and business operations.
"""

from datetime import UTC, datetime

import pytest

from backend.domain.models import Position, PositionTimeSeries
from backend.domain.services.position_calculator import PositionCalculator


class TestPositionCalculator:
    """Test cases for PositionCalculator business logic methods."""

    def test_market_value_computed_field(self):
        """Test market value computed field."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
        )

        # Test computed field
        assert position.market_value == 16000.0  # 100 * 160

    def test_market_value_zero_shares(self):
        """Test market value with zero shares."""
        position = Position(
            ticker="AAPL",
            shares=0.0,
            avg_cost=0.0,  # Must be zero when shares = 0
            total_invested=0.0,
            current_price=160.0,
        )

        assert position.market_value == 0.0

    def test_market_value_zero_price(self):
        """Test market value with zero price."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=0.0,
        )

        assert position.market_value == 0.0

    def test_calculate_portfolio_weight_normal_case(self):
        """Test portfolio weight calculation."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
        )

        total_portfolio_value = 80000.0
        weight = PositionCalculator.calculate_portfolio_weight(
            position, total_portfolio_value
        )

        expected_weight = 16000.0 / 80000.0  # 0.2
        assert weight == expected_weight

    def test_calculate_portfolio_weight_zero_portfolio_value(self):
        """Test portfolio weight calculation with zero portfolio value."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
        )

        weight = PositionCalculator.calculate_portfolio_weight(position, 0.0)
        assert weight == 0.0

    def test_calculate_portfolio_weight_negative_portfolio_value(self):
        """Test portfolio weight calculation with negative portfolio value."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
        )

        with pytest.raises(ValueError, match="Portfolio value cannot be negative"):
            PositionCalculator.calculate_portfolio_weight(position, -1000.0)

    def test_calculate_active_weight_positive(self):
        """Test active weight calculation with positive result."""
        portfolio_weight = 0.25
        benchmark_weight = 0.20
        active_weight = PositionCalculator.calculate_active_weight(
            portfolio_weight, benchmark_weight
        )
        assert abs(active_weight - 0.05) < 1e-10

    def test_calculate_active_weight_negative(self):
        """Test active weight calculation with negative result."""
        portfolio_weight = 0.15
        benchmark_weight = 0.20
        active_weight = PositionCalculator.calculate_active_weight(
            portfolio_weight, benchmark_weight
        )
        assert abs(active_weight - (-0.05)) < 1e-10

    def test_calculate_active_weight_zero(self):
        """Test active weight calculation with zero result."""
        portfolio_weight = 0.20
        benchmark_weight = 0.20
        active_weight = PositionCalculator.calculate_active_weight(
            portfolio_weight, benchmark_weight
        )
        assert active_weight == 0.0

    def test_unrealized_gain_loss_computed_field(self):
        """Test unrealized gain/loss computed field."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
            unrealized_gains=1000.0,
            unrealized_losses=0.0,
        )

        assert position.unrealized_gain_loss == 1000.0

    def test_update_position_weights_complete(self):
        """Test complete position weight update."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
            benchmark_weight=0.18,
        )

        total_portfolio_value = 80000.0
        updated_position = PositionCalculator.update_position_weights(
            position, total_portfolio_value=total_portfolio_value
        )

        expected_portfolio_weight = 16000.0 / 80000.0  # 0.2
        expected_active_weight = 0.2 - 0.18  # 0.02

        assert updated_position.portfolio_weight == expected_portfolio_weight
        assert abs(updated_position.active_weight - expected_active_weight) < 0.0001

    def test_update_position_weights_with_benchmark_override(self):
        """Test position weight update with benchmark override."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
            benchmark_weight=0.18,  # Original benchmark
        )

        total_portfolio_value = 80000.0
        new_benchmark_weight = 0.15
        updated_position = PositionCalculator.update_position_weights(
            position,
            total_portfolio_value=total_portfolio_value,
            benchmark_weight=new_benchmark_weight,
        )

        expected_portfolio_weight = 16000.0 / 80000.0  # 0.2
        expected_active_weight = 0.2 - 0.15  # 0.05

        assert updated_position.portfolio_weight == expected_portfolio_weight
        assert updated_position.benchmark_weight == new_benchmark_weight
        assert abs(updated_position.active_weight - expected_active_weight) < 0.0001

    def test_update_position_weights_zero_portfolio_value(self):
        """Test position weight update with zero portfolio value."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
        )

        updated_position = PositionCalculator.update_position_weights(
            position, total_portfolio_value=0.0
        )

        assert updated_position.portfolio_weight == 0.0

    def test_position_computed_fields(self):
        """Test position computed fields work correctly."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
            portfolio_weight=0.25,  # 25%
            benchmark_weight=0.20,  # 20%
        )

        # Test computed fields
        assert position.is_overweight is True
        assert position.is_underweight is False
        assert abs(position.active_weight - 0.05) < 1e-10

    def test_get_weight_deviation_pct_positive(self):
        """Test weight deviation percentage with positive active weight."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
            portfolio_weight=0.25,
            benchmark_weight=0.20,
        )

        deviation_pct = PositionCalculator.get_weight_deviation_pct(position)
        assert abs(deviation_pct - 5.0) < 1e-10  # 5%

    def test_get_weight_deviation_pct_negative(self):
        """Test weight deviation percentage with negative active weight."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
            portfolio_weight=0.15,
            benchmark_weight=0.20,
        )

        deviation_pct = PositionCalculator.get_weight_deviation_pct(position)
        assert abs(deviation_pct - (-5.0)) < 1e-10  # -5%

    def test_get_weight_deviation_pct_zero(self):
        """Test weight deviation percentage with zero active weight."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
            portfolio_weight=0.20,
            benchmark_weight=0.20,
        )

        deviation_pct = PositionCalculator.get_weight_deviation_pct(position)
        assert deviation_pct == 0.0

    def test_create_position_time_series_empty(self):
        """Test creating empty position time series."""
        time_series = PositionCalculator.create_position_time_series(
            "AAPL", "portfolio_123"
        )

        assert time_series.ticker == "AAPL"
        assert time_series.portfolio_id == "portfolio_123"
        assert time_series.length == 0

    def test_create_position_time_series_with_initial_position(self):
        """Test creating position time series with initial position."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
        )

        time_series = PositionCalculator.create_position_time_series(
            "AAPL", "portfolio_123", position
        )

        assert time_series.ticker == "AAPL"
        assert time_series.portfolio_id == "portfolio_123"
        assert time_series.length == 1
        assert time_series.get_latest_position() == position

    def test_add_position_to_time_series(self):
        """Test adding position to existing time series."""
        time_series = PositionTimeSeries(ticker="AAPL", portfolio_id="portfolio_123")

        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
        )

        PositionCalculator.add_position_to_time_series(time_series, position)

        assert time_series.length == 1
        assert time_series.get_latest_position() == position

    def test_time_series_get_latest_position(self):
        """Test getting latest position from time series."""
        position1 = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
            position_date=datetime(2023, 1, 1, tzinfo=UTC),
        )

        position2 = Position(
            ticker="AAPL",
            shares=110.0,
            avg_cost=150.0,
            total_invested=16500.0,
            current_price=165.0,
            position_date=datetime(2023, 1, 2, tzinfo=UTC),
        )

        time_series = PositionCalculator.create_position_time_series(
            "AAPL", "portfolio_123", position1
        )
        PositionCalculator.add_position_to_time_series(time_series, position2)

        latest = time_series.get_latest_position()
        assert latest == position2
        assert latest.shares == 110.0

    def test_update_position_returns_basic(self):
        """Test basic position return updates."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
        )

        updated_position = PositionCalculator.update_position_returns(
            position, daily_return=0.05, cumulative_return=0.10
        )

        assert updated_position.daily_return == 0.05
        assert updated_position.cumulative_return == 0.10

    def test_update_position_returns_calculated_cumulative(self):
        """Test position return updates with calculated cumulative return."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
            unrealized_gains=1000.0,
            unrealized_losses=0.0,
            realized_gains=500.0,
            realized_losses=0.0,
        )

        updated_position = PositionCalculator.update_position_returns(
            position, daily_return=0.02
        )

        expected_cumulative = (1000.0 + 500.0) / 15000.0  # 0.1
        assert updated_position.daily_return == 0.02
        assert abs(updated_position.cumulative_return - expected_cumulative) < 0.0001

    def test_update_position_returns_zero_invested(self):
        """Test position return updates with zero invested amount."""
        position = Position(
            ticker="AAPL",
            shares=0.0,
            avg_cost=0.0,
            total_invested=0.0,
            current_price=160.0,
        )

        updated_position = PositionCalculator.update_position_returns(
            position, daily_return=0.02
        )

        assert updated_position.daily_return == 0.02
        assert updated_position.cumulative_return == 0.0


class TestPositionCalculatorValidation:
    """Test validation and error handling."""

    def test_calculate_portfolio_weight_negative_portfolio_value_raises_error(self):
        """Test that negative portfolio value raises error."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
        )

        with pytest.raises(ValueError, match="Portfolio value cannot be negative"):
            PositionCalculator.calculate_portfolio_weight(position, -1000.0)

    def test_update_position_weights_negative_portfolio_value_raises_error(self):
        """Test that negative portfolio value in weight update raises error."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
        )

        with pytest.raises(ValueError, match="Portfolio value cannot be negative"):
            PositionCalculator.update_position_weights(
                position, total_portfolio_value=-1000.0
            )

    def test_update_position_weights_zero_portfolio_value_returns_zero_weight(self):
        """Test that zero portfolio value returns zero weight."""
        position = Position(
            ticker="AAPL",
            shares=100.0,
            avg_cost=150.0,
            total_invested=15000.0,
            current_price=160.0,
        )

        updated_position = PositionCalculator.update_position_weights(
            position, total_portfolio_value=0.0
        )

        assert updated_position.portfolio_weight == 0.0
