"""
Lightweight Position Calculator service for AWS Lambda functions.

Optimized for Lambda environment with minimal dependencies.
"""

from backend.shared.domain.portfolio import Portfolio, Position


class LambdaPositionCalculator:
    """
    Lightweight position calculator for Lambda functions.

    Provides portfolio calculations optimized for AWS Lambda environment.
    """

    def __init__(self) -> None:
        """Initialize the position calculator."""

    def calculate_portfolio_weights(self, portfolio: Portfolio) -> dict[str, float]:
        """
        Calculate position weights in portfolio.

        Args:
            portfolio: Portfolio to analyze

        Returns:
            Dictionary of ticker -> weight mappings
        """
        total_value = portfolio.total_market_value
        if total_value <= 0:
            return {}

        weights = {}
        for ticker, position in portfolio.positions.items():
            weights[ticker] = position.market_value / total_value

        # Add cash weight if any
        if portfolio.cash_balance > 0:
            weights["Cash"] = portfolio.cash_balance / total_value

        return weights

    def calculate_active_weights(
        self, portfolio: Portfolio, benchmark_weights: dict[str, float]
    ) -> dict[str, float]:
        """
        Calculate active weights vs benchmark.

        Args:
            portfolio: Portfolio to analyze
            benchmark_weights: Benchmark weight allocations

        Returns:
            Dictionary of ticker -> active_weight mappings
        """
        portfolio_weights = self.calculate_portfolio_weights(portfolio)
        active_weights = {}

        # Get all tickers from both portfolio and benchmark
        all_tickers = set(portfolio_weights.keys()) | set(benchmark_weights.keys())

        for ticker in all_tickers:
            portfolio_weight = portfolio_weights.get(ticker, 0.0)
            benchmark_weight = benchmark_weights.get(ticker, 0.0)
            active_weights[ticker] = portfolio_weight - benchmark_weight

        return active_weights

    def calculate_active_share(
        self, portfolio: Portfolio, benchmark_weights: dict[str, float]
    ) -> float:
        """
        Calculate active share metric.

        Args:
            portfolio: Portfolio to analyze
            benchmark_weights: Benchmark weight allocations

        Returns:
            Active share (0.0 to 1.0)
        """
        active_weights = self.calculate_active_weights(portfolio, benchmark_weights)
        total_absolute_active_weight = sum(
            abs(weight) for weight in active_weights.values()
        )
        return total_absolute_active_weight / 2.0

    def calculate_tracking_error(
        self, portfolio_returns: list[float], benchmark_returns: list[float]
    ) -> float:
        """
        Calculate tracking error between portfolio and benchmark.

        Args:
            portfolio_returns: List of portfolio daily returns
            benchmark_returns: List of benchmark daily returns

        Returns:
            Annualized tracking error
        """
        if (
            len(portfolio_returns) != len(benchmark_returns)
            or len(portfolio_returns) < 2
        ):
            return 0.0

        # Calculate active returns
        active_returns = [
            p_ret - b_ret
            for p_ret, b_ret in zip(portfolio_returns, benchmark_returns, strict=False)
        ]

        # Calculate standard deviation of active returns
        mean_active_return = sum(active_returns) / len(active_returns)
        variance = sum((ret - mean_active_return) ** 2 for ret in active_returns) / (
            len(active_returns) - 1
        )

        daily_tracking_error = variance**0.5

        # Annualize (assuming 252 trading days)
        return daily_tracking_error * (252**0.5)

    def calculate_information_ratio(
        self, portfolio_returns: list[float], benchmark_returns: list[float]
    ) -> float:
        """
        Calculate information ratio.

        Args:
            portfolio_returns: List of portfolio daily returns
            benchmark_returns: List of benchmark daily returns

        Returns:
            Information ratio
        """
        if (
            len(portfolio_returns) != len(benchmark_returns)
            or len(portfolio_returns) < 2
        ):
            return 0.0

        # Calculate active returns
        active_returns = [
            p_ret - b_ret
            for p_ret, b_ret in zip(portfolio_returns, benchmark_returns, strict=False)
        ]

        # Calculate mean active return and tracking error
        mean_active_return = sum(active_returns) / len(active_returns)

        # Annualize mean active return
        annualized_active_return = mean_active_return * 252

        # Calculate tracking error
        tracking_error = self.calculate_tracking_error(
            portfolio_returns, benchmark_returns
        )

        if tracking_error == 0:
            return 0.0

        return annualized_active_return / tracking_error

    def calculate_concentration_risk(self, portfolio: Portfolio) -> dict[str, float]:
        """
        Calculate concentration risk metrics.

        Args:
            portfolio: Portfolio to analyze

        Returns:
            Dictionary with concentration metrics
        """
        weights = self.calculate_portfolio_weights(portfolio)

        if not weights:
            return {
                "largest_position": 0.0,
                "top_5_concentration": 0.0,
                "top_10_concentration": 0.0,
                "herfindahl_index": 0.0,
            }

        # Sort weights by value
        sorted_weights = sorted(weights.values(), reverse=True)

        # Calculate metrics
        largest_position = sorted_weights[0] if sorted_weights else 0.0
        top_5_concentration = sum(sorted_weights[:5])
        top_10_concentration = sum(sorted_weights[:10])

        # Herfindahl-Hirschman Index
        herfindahl_index = sum(weight**2 for weight in weights.values())

        return {
            "largest_position": largest_position,
            "top_5_concentration": top_5_concentration,
            "top_10_concentration": top_10_concentration,
            "herfindahl_index": herfindahl_index,
        }

    def calculate_position_attribution(
        self, position: Position, benchmark_return: float, period_days: int = 1
    ) -> dict[str, float]:
        """
        Calculate position-level attribution.

        Args:
            position: Position to analyze
            benchmark_return: Benchmark return for the period
            period_days: Number of days in the period

        Returns:
            Dictionary with attribution metrics
        """
        # Calculate position return
        if position.total_invested <= 0:
            position_return = 0.0
        else:
            total_gain_loss = (
                position.realized_gain_loss + position.unrealized_gain_loss
            )
            position_return = total_gain_loss / position.total_invested

        # Calculate attribution components
        allocation_effect = position.active_weight * benchmark_return
        selection_effect = position.portfolio_weight * (
            position_return - benchmark_return
        )
        interaction_effect = position.active_weight * (
            position_return - benchmark_return
        )

        total_attribution = allocation_effect + selection_effect + interaction_effect

        return {
            "position_return": position_return,
            "allocation_effect": allocation_effect,
            "selection_effect": selection_effect,
            "interaction_effect": interaction_effect,
            "total_attribution": total_attribution,
        }

    def update_position_weights(
        self, portfolio: Portfolio, benchmark_weights: dict[str, float] | None = None
    ) -> Portfolio:
        """
        Update position weights in portfolio.

        Args:
            portfolio: Portfolio to update
            benchmark_weights: Optional benchmark weights

        Returns:
            Updated portfolio with correct weights
        """
        total_value = portfolio.total_market_value

        if total_value <= 0:
            return portfolio

        # Update portfolio weights
        for ticker, position in portfolio.positions.items():
            position.portfolio_weight = position.market_value / total_value

            # Update benchmark weight if provided
            if benchmark_weights:
                position.benchmark_weight = benchmark_weights.get(ticker, 0.0)

        # Update portfolio-level active share
        if benchmark_weights:
            portfolio.active_share = self.calculate_active_share(
                portfolio, benchmark_weights
            )

        return portfolio

    def validate_portfolio_consistency(self, portfolio: Portfolio) -> list[str]:
        """
        Validate portfolio for consistency issues.

        Args:
            portfolio: Portfolio to validate

        Returns:
            List of validation error messages
        """
        errors = []

        # Check portfolio weights sum
        total_weight = sum(pos.portfolio_weight for pos in portfolio.positions.values())
        cash_weight = (
            portfolio.cash_balance / portfolio.total_market_value
            if portfolio.total_market_value > 0
            else 0
        )
        total_weight += cash_weight

        if abs(total_weight - 1.0) > 0.02:  # 2% tolerance
            errors.append(f"Portfolio weights sum to {total_weight:.3f}, expected ~1.0")

        # Check for negative values
        for ticker, position in portfolio.positions.items():
            if position.shares < 0:
                errors.append(f"Negative shares for {ticker}: {position.shares}")
            if position.current_price < 0:
                errors.append(f"Negative price for {ticker}: {position.current_price}")

        if portfolio.cash_balance < 0:
            errors.append(f"Negative cash balance: {portfolio.cash_balance}")

        return errors
