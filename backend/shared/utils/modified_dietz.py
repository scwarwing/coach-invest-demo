"""
Modified Dietz Method Utility for Performance Calculation

This module provides an optimized implementation of the Modified Dietz method
for calculating daily returns and cumulative returns efficiently using generators.

The Modified Dietz method is used to calculate time-weighted returns that account
for cash flows during the measurement period.

Formula: R = (EMV - BMV - NCF) / (BMV + Σ(CFi x Wi))

Where:
- EMV = Ending Market Value
- BMV = Beginning Market Value
- NCF = Net Cash Flow
- CFᵢ = Individual cash flows
- Wᵢ = Weight of each cash flow (time-based)
"""

import logging
from collections.abc import Generator
from datetime import date
from typing import NamedTuple

logger = logging.getLogger(__name__)


class CashFlow(NamedTuple):
    """Represents a cash flow event."""

    date: date
    amount: float  # Positive for inflows, negative for outflows
    weight: float = 0.0  # For end-of-day assumption, weight is 0


class ReturnCalculation(NamedTuple):
    """Result of a daily return calculation."""

    date: date
    daily_return: float
    cumulative_return: float
    beginning_value: float
    ending_value: float
    net_cash_flow: float


class ModifiedDietzCalculator:
    """
    Optimized Modified Dietz calculator using generator pattern for efficient
    incremental calculation of daily and cumulative returns.
    """

    def __init__(self, end_of_day_assumption: bool = True) -> None:
        """
        Initialize the Modified Dietz calculator.

        Args:
            end_of_day_assumption: If True, assumes all cash flows occur at end of day (Wᵢ = 0)
        """
        self.end_of_day_assumption = end_of_day_assumption
        self.logger = logger

    def calculate_returns_series(
        self,
        market_values: dict[date, float],
        cash_flows: dict[date, list[CashFlow]],
        start_date: date,
        end_date: date,
    ) -> Generator[ReturnCalculation, None, None]:
        """
        Generate a series of daily return calculations using Modified Dietz method.

        This generator yields daily return calculations incrementally, avoiding
        recalculation of past periods for improved performance.

        Args:
            market_values: Dictionary mapping dates to market values
            cash_flows: Dictionary mapping dates to lists of cash flows
            start_date: Start date for calculations
            end_date: End date for calculations

        Yields:
            ReturnCalculation objects for each trading day
        """
        if not market_values:
            self.logger.warning("No market values provided for return calculation")
            return

        # Sort dates to ensure chronological processing
        sorted_dates = sorted([d for d in market_values if start_date <= d <= end_date])

        if not sorted_dates:
            self.logger.warning(
                "No market values found between %s and %s", start_date, end_date
            )
            return

        # Initialize cumulative return tracking
        cumulative_return = 0.0

        for i, current_date in enumerate(sorted_dates):
            try:
                if i == 0:
                    # First day: no previous day to compare against
                    daily_return = 0.0
                    cumulative_return = 0.0
                else:
                    previous_date = sorted_dates[i - 1]
                    daily_return = self._calculate_single_day_return(
                        current_date=current_date,
                        previous_date=previous_date,
                        current_value=market_values[current_date],
                        previous_value=market_values[previous_date],
                        cash_flows=cash_flows.get(current_date, []),
                    )

                    # Update cumulative return: (1 + cumulative) * (1 + daily) - 1
                    cumulative_return = (1 + cumulative_return) * (1 + daily_return) - 1

                # Get cash flow for the day
                day_cash_flows = cash_flows.get(current_date, [])
                net_cash_flow = sum(cf.amount for cf in day_cash_flows)

                # Yield the calculation result
                yield ReturnCalculation(
                    date=current_date,
                    daily_return=daily_return,
                    cumulative_return=cumulative_return,
                    beginning_value=market_values[sorted_dates[i - 1]]
                    if i > 0
                    else market_values[current_date],
                    ending_value=market_values[current_date],
                    net_cash_flow=net_cash_flow,
                )

            except Exception as e:
                self.logger.exception(
                    "Error calculating return for %s: %s", current_date, e
                )
                # Yield zero return for error cases to maintain continuity
                yield ReturnCalculation(
                    date=current_date,
                    daily_return=0.0,
                    cumulative_return=cumulative_return,
                    beginning_value=market_values.get(sorted_dates[i - 1], 0.0)
                    if i > 0
                    else 0.0,
                    ending_value=market_values.get(current_date, 0.0),
                    net_cash_flow=0.0,
                )

    def _calculate_single_day_return(
        self,
        current_date: date,
        previous_date: date,
        current_value: float,
        previous_value: float,
        cash_flows: list[CashFlow],
    ) -> float:
        """
        Calculate daily return for a single day using Modified Dietz method with robust safeguards.

        Args:
            current_date: Current trading date
            previous_date: Previous trading date
            current_value: Market value at end of current day
            previous_value: Market value at end of previous day
            cash_flows: List of cash flows during current day

        Returns:
            Daily return using Modified Dietz method
        """
        try:
            # EMV = Ending Market Value
            emv = current_value

            # BMV = Beginning Market Value
            bmv = previous_value

            # Data quality checks
            if bmv <= 0:
                # Cannot calculate meaningful return with zero or negative beginning value
                return 0.0

            # Minimum market value threshold to avoid extreme returns from tiny positions
            min_market_value = 1.0  # $1 minimum
            if bmv < min_market_value:
                self.logger.warning(
                    "Very small beginning market value on %s: $%s, skipping return calculation to avoid extreme values",
                    current_date,
                    bmv,
                )
                return 0.0

            # NCF = Net Cash Flow (sum of all cash flows)
            ncf = sum(cf.amount for cf in cash_flows)

            if self.end_of_day_assumption:
                # Simplified Modified Dietz: all cash flows at end of day (Wi = 0)
                daily_return = (emv - bmv - ncf) / bmv
            else:
                # Full Modified Dietz with time-weighted cash flows
                # R = (EMV - BMV - NCF) / (BMV + Σ(CFi x Wi))
                weighted_cash_flows = sum(cf.amount * cf.weight for cf in cash_flows)
                denominator = bmv + weighted_cash_flows

                if denominator <= 0:
                    return 0.0

                daily_return = (emv - bmv - ncf) / denominator

            # Enhanced sanity checks with detailed logging
            if abs(daily_return) > 1.0:  # More conservative cap at ±100%
                self.logger.warning(
                    "Large daily return detected on %s: %s (EMV=$%s, BMV=$%s, NCF=$%s), capping to reasonable range",
                    current_date,
                    daily_return,
                    emv,
                    bmv,
                    ncf,
                )
                daily_return = max(
                    -0.5, min(1.0, daily_return)
                )  # Cap between -50% and +100%

            return daily_return

        except Exception as e:
            self.logger.exception(
                "Failed to calculate daily return for %s: %s", current_date, e
            )
            return 0.0

    def calculate_cumulative_return(self, daily_returns: list[float]) -> float:
        """
        Calculate cumulative return from a series of daily returns.

        Args:
            daily_returns: List of daily returns

        Returns:
            Cumulative return
        """
        try:
            cumulative = 0.0
            for daily_return in daily_returns:
                cumulative = (1 + cumulative) * (1 + daily_return) - 1
            return cumulative
        except Exception as e:
            self.logger.exception("Failed to calculate cumulative return: %s", e)
            return 0.0


# Convenience functions for backward compatibility and ease of use


def calculate_position_returns(
    market_values: dict[date, float],
    cash_flows: dict[date, list[CashFlow]],
    start_date: date,
    end_date: date,
) -> list[ReturnCalculation]:
    """
    Calculate position returns using Modified Dietz method.

    Args:
        market_values: Dictionary mapping dates to market values
        cash_flows: Dictionary mapping dates to lists of cash flows
        start_date: Start date for calculations
        end_date: End date for calculations

    Returns:
        List of ReturnCalculation objects
    """
    calculator = ModifiedDietzCalculator()
    return list(
        calculator.calculate_returns_series(
            market_values, cash_flows, start_date, end_date
        )
    )


def calculate_portfolio_returns(
    portfolio_values: dict[date, float],
    portfolio_cash_flows: dict[date, list[CashFlow]],
    start_date: date,
    end_date: date,
) -> list[ReturnCalculation]:
    """
    Calculate portfolio returns using Modified Dietz method.

    Args:
        portfolio_values: Dictionary mapping dates to total portfolio values
        portfolio_cash_flows: Dictionary mapping dates to lists of portfolio cash flows
        start_date: Start date for calculations
        end_date: End date for calculations

    Returns:
        List of ReturnCalculation objects
    """
    calculator = ModifiedDietzCalculator()
    return list(
        calculator.calculate_returns_series(
            portfolio_values, portfolio_cash_flows, start_date, end_date
        )
    )
