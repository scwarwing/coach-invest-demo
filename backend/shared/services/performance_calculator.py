"""
Performance calculation service for AWS Lambda functions.

Provides performance metrics calculations optimized for Lambda environment.
"""

import statistics

from backend.shared.domain.portfolio import Portfolio, Position


class LambdaPerformanceCalculator:
    """
    Performance calculator optimized for Lambda functions.

    Provides portfolio performance calculations with minimal dependencies.
    """

    def __init__(self) -> None:
        """Initialize the performance calculator."""

    def calculate_portfolio_return(
        self, portfolio: Portfolio, period_days: int = 1
    ) -> dict[str, float]:
        """
        Calculate portfolio return metrics.

        Args:
            portfolio: Portfolio to analyze
            period_days: Period for return calculation

        Returns:
            Dictionary with return metrics
        """
        total_invested = portfolio.total_invested
        total_market_value = portfolio.total_market_value

        if total_invested <= 0:
            return {
                "total_return": 0.0,
                "total_return_pct": 0.0,
                "daily_return": 0.0,
                "annualized_return": 0.0,
            }

        # Calculate returns
        total_return = total_market_value - total_invested
        total_return_pct = (total_return / total_invested) * 100

        # Estimate daily return (simplified)
        daily_return = total_return_pct / max(period_days, 1)

        # Annualize return
        annualized_return = (
            (1 + total_return_pct / 100) ** (365 / max(period_days, 1))
        ) - 1
        annualized_return *= 100

        return {
            "total_return": total_return,
            "total_return_pct": total_return_pct,
            "daily_return": daily_return,
            "annualized_return": annualized_return,
        }

    def calculate_risk_metrics(self, daily_returns: list[float]) -> dict[str, float]:
        """
        Calculate risk metrics from daily returns.

        Args:
            daily_returns: List of daily return percentages

        Returns:
            Dictionary with risk metrics
        """
        if len(daily_returns) < 2:
            return {
                "volatility": 0.0,
                "sharpe_ratio": 0.0,
                "max_drawdown": 0.0,
                "var_95": 0.0,
            }

        # Calculate volatility (annualized)
        daily_std = statistics.stdev(daily_returns)
        volatility = daily_std * (252**0.5)  # Annualize

        # Calculate Sharpe ratio (assuming risk-free rate of 0)
        mean_return = statistics.mean(daily_returns)
        annualized_return = mean_return * 252
        sharpe_ratio = annualized_return / volatility if volatility > 0 else 0.0

        # Calculate max drawdown
        cumulative_returns = []
        cumulative = 0.0
        for ret in daily_returns:
            cumulative = (1 + cumulative) * (1 + ret / 100) - 1
            cumulative_returns.append(cumulative)

        peak = cumulative_returns[0]
        max_drawdown = 0.0

        for cum_ret in cumulative_returns:
            peak = max(peak, cum_ret)
            drawdown = (peak - cum_ret) / (1 + peak) if peak > 0 else 0.0
            max_drawdown = max(max_drawdown, drawdown)

        # Calculate VaR (95% confidence)
        sorted_returns = sorted(daily_returns)
        var_index = int(len(sorted_returns) * 0.05)
        var_95 = sorted_returns[var_index] if var_index < len(sorted_returns) else 0.0

        return {
            "volatility": volatility,
            "sharpe_ratio": sharpe_ratio,
            "max_drawdown": max_drawdown * 100,  # Convert to percentage
            "var_95": var_95,
        }

    def calculate_benchmark_comparison(
        self, portfolio_returns: list[float], benchmark_returns: list[float]
    ) -> dict[str, float]:
        """
        Calculate portfolio vs benchmark comparison metrics.

        Args:
            portfolio_returns: Portfolio daily returns
            benchmark_returns: Benchmark daily returns

        Returns:
            Dictionary with comparison metrics
        """
        if (
            len(portfolio_returns) != len(benchmark_returns)
            or len(portfolio_returns) < 2
        ):
            return {
                "alpha": 0.0,
                "beta": 0.0,
                "correlation": 0.0,
                "tracking_error": 0.0,
                "information_ratio": 0.0,
                "up_capture": 0.0,
                "down_capture": 0.0,
            }

        # Calculate alpha and beta using simple linear regression
        portfolio_mean = statistics.mean(portfolio_returns)
        benchmark_mean = statistics.mean(benchmark_returns)

        # Calculate covariance and variance
        covariance = sum(
            (p - portfolio_mean) * (b - benchmark_mean)
            for p, b in zip(portfolio_returns, benchmark_returns, strict=False)
        ) / (len(portfolio_returns) - 1)

        benchmark_variance = sum(
            (b - benchmark_mean) ** 2 for b in benchmark_returns
        ) / (len(benchmark_returns) - 1)

        # Beta calculation
        beta = covariance / benchmark_variance if benchmark_variance > 0 else 0.0

        # Alpha calculation (annualized)
        alpha = (portfolio_mean - benchmark_mean - beta * benchmark_mean) * 252

        # Correlation
        portfolio_std = statistics.stdev(portfolio_returns)
        benchmark_std = statistics.stdev(benchmark_returns)
        correlation = (
            covariance / (portfolio_std * benchmark_std)
            if portfolio_std > 0 and benchmark_std > 0
            else 0.0
        )

        # Tracking error
        active_returns = [
            p - b for p, b in zip(portfolio_returns, benchmark_returns, strict=False)
        ]
        tracking_error = (
            statistics.stdev(active_returns) * (252**0.5)
            if len(active_returns) > 1
            else 0.0
        )

        # Information ratio
        mean_active_return = statistics.mean(active_returns) * 252
        information_ratio = (
            mean_active_return / tracking_error if tracking_error > 0 else 0.0
        )

        # Up/Down capture ratios
        up_periods = [
            (p, b)
            for p, b in zip(portfolio_returns, benchmark_returns, strict=False)
            if b > 0
        ]
        down_periods = [
            (p, b)
            for p, b in zip(portfolio_returns, benchmark_returns, strict=False)
            if b < 0
        ]

        up_capture = 0.0
        if up_periods:
            up_portfolio_avg = statistics.mean([p for p, b in up_periods])
            up_benchmark_avg = statistics.mean([b for p, b in up_periods])
            up_capture = (
                up_portfolio_avg / up_benchmark_avg if up_benchmark_avg != 0 else 0.0
            )

        down_capture = 0.0
        if down_periods:
            down_portfolio_avg = statistics.mean([p for p, b in down_periods])
            down_benchmark_avg = statistics.mean([b for p, b in down_periods])
            down_capture = (
                down_portfolio_avg / down_benchmark_avg
                if down_benchmark_avg != 0
                else 0.0
            )

        return {
            "alpha": alpha,
            "beta": beta,
            "correlation": correlation,
            "tracking_error": tracking_error,
            "information_ratio": information_ratio,
            "up_capture": up_capture,
            "down_capture": down_capture,
        }

    def calculate_position_performance(self, position: Position) -> dict[str, float]:
        """
        Calculate individual position performance metrics.

        Args:
            position: Position to analyze

        Returns:
            Dictionary with position performance metrics
        """
        if position.total_invested <= 0:
            return {
                "total_return": 0.0,
                "total_return_pct": 0.0,
                "unrealized_return_pct": 0.0,
                "realized_return_pct": 0.0,
                "current_weight": 0.0,
            }

        # Calculate returns
        total_return = position.realized_gain_loss + position.unrealized_gain_loss
        total_return_pct = (total_return / position.total_invested) * 100

        unrealized_return_pct = (
            position.unrealized_gain_loss / position.total_invested
        ) * 100
        realized_return_pct = (
            position.realized_gain_loss / position.total_invested
        ) * 100

        return {
            "total_return": total_return,
            "total_return_pct": total_return_pct,
            "unrealized_return_pct": unrealized_return_pct,
            "realized_return_pct": realized_return_pct,
            "current_weight": position.portfolio_weight,
            "market_value": position.market_value,
        }

    def calculate_portfolio_attribution(
        self,
        portfolio: Portfolio,
        benchmark_weights: dict[str, float],
        benchmark_returns: dict[str, float],
    ) -> dict[str, dict[str, float]]:
        """
        Calculate portfolio attribution analysis.

        Args:
            portfolio: Portfolio to analyze
            benchmark_weights: Benchmark weights by ticker
            benchmark_returns: Benchmark returns by ticker

        Returns:
            Dictionary with attribution analysis by position
        """
        attribution = {}

        for ticker, position in portfolio.positions.items():
            benchmark_weight = benchmark_weights.get(ticker, 0.0)
            benchmark_return = benchmark_returns.get(ticker, 0.0)

            # Calculate position return
            if position.total_invested > 0:
                position_return = (
                    (position.realized_gain_loss + position.unrealized_gain_loss)
                    / position.total_invested
                ) * 100
            else:
                position_return = 0.0

            # Attribution effects
            allocation_effect = (
                position.portfolio_weight - benchmark_weight
            ) * benchmark_return
            selection_effect = benchmark_weight * (position_return - benchmark_return)
            interaction_effect = (position.portfolio_weight - benchmark_weight) * (
                position_return - benchmark_return
            )

            total_effect = allocation_effect + selection_effect + interaction_effect

            attribution[ticker] = {
                "allocation_effect": allocation_effect,
                "selection_effect": selection_effect,
                "interaction_effect": interaction_effect,
                "total_effect": total_effect,
                "position_return": position_return,
                "benchmark_return": benchmark_return,
                "active_weight": position.portfolio_weight - benchmark_weight,
            }

        return attribution

    def calculate_rolling_metrics(
        self, returns: list[float], window_size: int = 30
    ) -> list[dict[str, float]]:
        """
        Calculate rolling performance metrics.

        Args:
            returns: List of daily returns
            window_size: Rolling window size in days

        Returns:
            List of rolling metrics dictionaries
        """
        rolling_metrics = []

        for i in range(window_size - 1, len(returns)):
            window_returns = returns[i - window_size + 1 : i + 1]

            if len(window_returns) >= 2:
                volatility = statistics.stdev(window_returns) * (252**0.5)
                mean_return = statistics.mean(window_returns) * 252
                sharpe_ratio = mean_return / volatility if volatility > 0 else 0.0

                rolling_metrics.append(
                    {
                        "date_index": i,
                        "volatility": volatility,
                        "annualized_return": mean_return,
                        "sharpe_ratio": sharpe_ratio,
                    }
                )

        return rolling_metrics

    def generate_performance_summary(
        self,
        portfolio: Portfolio,
        daily_returns: list[float] | None = None,
        benchmark_returns: list[float] | None = None,
    ) -> dict[str, any]:
        """
        Generate comprehensive performance summary.

        Args:
            portfolio: Portfolio to analyze
            daily_returns: Portfolio daily returns (optional)
            benchmark_returns: Benchmark daily returns (optional)

        Returns:
            Comprehensive performance summary
        """
        summary = {
            "portfolio_metrics": self.calculate_portfolio_return(portfolio),
            "positions": {},
            "risk_metrics": {},
            "benchmark_comparison": {},
        }

        # Position-level metrics
        for ticker, position in portfolio.positions.items():
            summary["positions"][ticker] = self.calculate_position_performance(position)

        # Risk metrics
        if daily_returns:
            summary["risk_metrics"] = self.calculate_risk_metrics(daily_returns)

        # Benchmark comparison
        if daily_returns and benchmark_returns:
            summary["benchmark_comparison"] = self.calculate_benchmark_comparison(
                daily_returns, benchmark_returns
            )

        return summary
