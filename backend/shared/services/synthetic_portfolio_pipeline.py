"""
Synthetic Portfolio Pipeline for creating and managing synthetic portfolios.

This pipeline provides:
1. Factory methods for creating benchmark portfolios (upstream)
2. Service operations for performance calculations and comparisons (downstream)

Flow: Factory creates SyntheticPortfolio → Service processes snapshots and analytics
"""

import uuid
from datetime import UTC, datetime

from backend.shared.domain.synthetic_portfolio import (
    SyntheticPortfolio,
    SyntheticPortfolioSnapshot,
)
from backend.shared.utils.dynamodb_utils import DynamoDBSerializer


class SyntheticPortfolioFactory:
    """Factory for creating common synthetic portfolio benchmarks."""

    @staticmethod
    def create_custom_weighted(
        portfolio_id: str,
        user_id: str,
        target_allocations: dict[str, float],
        description: str,
        strategy_rationale: str | None = None,
    ) -> SyntheticPortfolio:
        """
        Create a custom weighted synthetic portfolio.

        Args:
            portfolio_id: Original portfolio identifier
            user_id: User identifier
            target_allocations: Dictionary of ticker -> weight (must sum to 1.0)
            description: Portfolio description
            strategy_rationale: Optional strategy explanation

        Returns:
            SyntheticPortfolio with custom allocations
        """
        # Validate allocations sum to 1.0
        total_allocation = sum(target_allocations.values())
        if abs(total_allocation - 1.0) > 0.001:
            msg = f"Target allocations must sum to 1.0, got {total_allocation}"
            raise ValueError(msg)

        synthetic_portfolio_id = f"{portfolio_id}_custom_{uuid.uuid4().hex[:8]}"

        return SyntheticPortfolio(
            synthetic_portfolio_id=synthetic_portfolio_id,
            portfolio_id=portfolio_id,
            user_id=user_id,
            creation_method="custom_weighted",
            target_allocations=target_allocations,
            daily_return=0.0,
            cumulative_return=0.0,
            description=description,
            strategy_rationale=strategy_rationale or "Custom weighted allocation",
        )

    @staticmethod
    def create_equal_weighted(
        portfolio_id: str,
        user_id: str,
        tickers: list[str],
        description: str | None = None,
        strategy_rationale: str | None = None,
    ) -> SyntheticPortfolio:
        """
        Create an equal weighted synthetic portfolio.

        Args:
            portfolio_id: Original portfolio identifier
            user_id: User identifier
            tickers: List of stock tickers
            description: Optional portfolio description
            strategy_rationale: Optional strategy explanation

        Returns:
            SyntheticPortfolio with equal allocations
        """
        if not tickers:
            msg = "At least one ticker is required"
            raise ValueError(msg)

        # Create equal weights
        equal_weight = 1.0 / len(tickers)
        target_allocations = {ticker.upper(): equal_weight for ticker in tickers}

        synthetic_portfolio_id = f"{portfolio_id}_equal_weighted"

        return SyntheticPortfolio(
            synthetic_portfolio_id=synthetic_portfolio_id,
            portfolio_id=portfolio_id,
            user_id=user_id,
            creation_method="equal_weighted",
            target_allocations=target_allocations,
            daily_return=0.0,
            cumulative_return=0.0,
            description=description
            or f"Equal weighted portfolio with {len(tickers)} positions",
            strategy_rationale=strategy_rationale
            or "Equal weight allocation across all positions",
        )

    @staticmethod
    def create_market_cap_weighted(
        portfolio_id: str,
        user_id: str,
        ticker_market_caps: dict[str, float],
        description: str | None = None,
        strategy_rationale: str | None = None,
    ) -> SyntheticPortfolio:
        """
        Create a market cap weighted synthetic portfolio.

        Args:
            portfolio_id: Original portfolio identifier
            user_id: User identifier
            ticker_market_caps: Dictionary of ticker -> market cap
            description: Optional portfolio description
            strategy_rationale: Optional strategy explanation

        Returns:
            SyntheticPortfolio with market cap weighted allocations
        """
        if not ticker_market_caps:
            msg = "At least one ticker with market cap is required"
            raise ValueError(msg)

        # Calculate market cap weights
        total_market_cap = sum(ticker_market_caps.values())
        if total_market_cap <= 0:
            msg = "Total market cap must be positive"
            raise ValueError(msg)

        target_allocations = {
            ticker.upper(): market_cap / total_market_cap
            for ticker, market_cap in ticker_market_caps.items()
        }

        synthetic_portfolio_id = f"{portfolio_id}_market_cap_weighted"

        return SyntheticPortfolio(
            synthetic_portfolio_id=synthetic_portfolio_id,
            portfolio_id=portfolio_id,
            user_id=user_id,
            creation_method="market_cap_weighted",
            target_allocations=target_allocations,
            daily_return=0.0,
            cumulative_return=0.0,
            description=description
            or f"Market cap weighted portfolio with {len(ticker_market_caps)} positions",
            strategy_rationale=strategy_rationale
            or "Market capitalization weighted allocation",
        )


class SyntheticPortfolioService:
    """
    Service for managing synthetic portfolio operations and calculations.

    This service works downstream from SyntheticPortfolioFactory:
    - Factory creates the portfolio definition with allocations
    - Service processes daily snapshots, performance metrics, and comparisons
    """

    def __init__(self, factory: SyntheticPortfolioFactory | None = None) -> None:
        self.factory = factory or SyntheticPortfolioFactory()
        self.snapshots_cache: dict[str, list[SyntheticPortfolioSnapshot]] = {}

        # DynamoDB tables
        import boto3

        self.dynamodb = boto3.resource("dynamodb")
        self.synthetic_portfolios_table = self.dynamodb.Table(
            "llm-investing-coach-dev-synthetic-portfolios"
        )
        self.snapshots_table = self.dynamodb.Table(
            "llm-investing-coach-dev-synthetic-portfolio-snapshots"
        )

    def _log(self, level: str, message: str) -> None:
        """Log message with appropriate level."""
        import logging

        logger = logging.getLogger(__name__)
        getattr(logger, level)(message)

    def _calculate_volatility_from_snapshots(
        self,
        synthetic_portfolio_id: str,
        current_trading_date: datetime,
        current_daily_return: float,
    ) -> float:
        """
        Calculate volatility from historical daily returns (30-day rolling window).

        Args:
            synthetic_portfolio_id: ID of the synthetic portfolio
            current_trading_date: Current trading date
            current_daily_return: Current daily return to include

        Returns:
            Volatility (standard deviation of daily returns)
        """
        try:
            current_date_str = current_trading_date.strftime("%Y-%m-%dT%H:%M:%S+00:00")

            # Get all snapshots before the current date (excluding current)
            response = self.snapshots_table.query(
                KeyConditionExpression="synthetic_portfolio_id = :portfolio_id AND trading_date < :current_date",
                ExpressionAttributeValues={
                    ":portfolio_id": synthetic_portfolio_id,
                    ":current_date": current_date_str,
                },
                ScanIndexForward=False,  # Most recent first
                Limit=50,  # Get enough to check for 30+ days
            )

            previous_snapshots = response.get("Items", [])

            # Need at least 30 previous snapshots to calculate meaningful volatility
            if len(previous_snapshots) >= 30:
                daily_returns = []
                # Collect daily returns from previous snapshots
                for snapshot in previous_snapshots:
                    snapshot_daily_return = float(snapshot.get("daily_return", 0.0))
                    if snapshot_daily_return != 0.0:  # Skip inception (0 return)
                        daily_returns.append(snapshot_daily_return)

                # Add current daily return if not inception
                if current_daily_return != 0.0:
                    daily_returns.append(current_daily_return)

                # Need at least 30 non-zero returns for meaningful volatility
                if len(daily_returns) >= 30:
                    import statistics

                    # Use the most recent 30 returns for volatility calculation
                    recent_returns = daily_returns[:30]
                    volatility = statistics.stdev(recent_returns)
                    self._log(
                        "info",
                        f"Calculated volatility from {len(recent_returns)} daily returns (30-day window): {volatility:.6f}",
                    )
                    return volatility
                self._log(
                    "info",
                    f"Not enough non-zero returns for 30-day volatility calculation (have {len(daily_returns)}, need 30)",
                )
                return 0.0
            self._log(
                "info",
                f"Not enough previous snapshots for volatility calculation (have {len(previous_snapshots)}, need 30)",
            )
            return 0.0

        except Exception as e:
            self._log("warning", f"Error calculating volatility: {e}")
            return 0.0

    def _fetch_market_data_from_dynamodb(
        self, tickers: list[str], start_date: str, end_date: str
    ) -> dict[str, dict[str, float]]:
        """
        Fetch market data directly from DynamoDB market data table.

        Args:
            tickers: List of stock tickers
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)

        Returns:
            Market data in format {ticker: {date: price}}
        """
        try:
            # Initialize market data table
            market_data_table = self.dynamodb.Table(
                "llm-investing-coach-dev-market-data"
            )

            all_market_data = {}

            for ticker in tickers:
                try:
                    self._log(
                        "info",
                        f"Fetching market data for {ticker} from {start_date} to {end_date}",
                    )

                    # Query market data table for this ticker within date range
                    response = market_data_table.query(
                        KeyConditionExpression="ticker = :ticker AND trading_date BETWEEN :start_date AND :end_date",
                        ExpressionAttributeValues={
                            ":ticker": ticker,
                            ":start_date": start_date,
                            ":end_date": end_date,
                        },
                        ScanIndexForward=True,  # Oldest first
                    )

                    ticker_data = {}
                    items = response.get("Items", [])

                    for item in items:
                        trading_date = item.get("trading_date")

                        # Extract price from closing_price field
                        price = None
                        if "closing_price" in item:
                            price = float(item["closing_price"])

                        if price and trading_date:
                            ticker_data[trading_date] = price

                    all_market_data[ticker] = ticker_data
                    self._log(
                        "info", f"Fetched {len(ticker_data)} price points for {ticker}"
                    )

                    # Handle pagination if needed
                    while "LastEvaluatedKey" in response:
                        response = market_data_table.query(
                            KeyConditionExpression="ticker = :ticker AND trading_date BETWEEN :start_date AND :end_date",
                            ExpressionAttributeValues={
                                ":ticker": ticker,
                                ":start_date": start_date,
                                ":end_date": end_date,
                            },
                            ScanIndexForward=True,
                            ExclusiveStartKey=response["LastEvaluatedKey"],
                        )

                        additional_items = response.get("Items", [])
                        for item in additional_items:
                            trading_date = item.get("trading_date")

                            # Extract price from closing_price field
                            price = None
                            if "closing_price" in item:
                                price = float(item["closing_price"])

                            if price and trading_date:
                                all_market_data[ticker][trading_date] = price

                    self._log(
                        "info",
                        f"Total {len(all_market_data[ticker])} price points for {ticker} (including pagination)",
                    )

                except Exception as e:
                    self._log(
                        "warning", f"Error fetching market data for {ticker}: {e}"
                    )
                    all_market_data[ticker] = {}

            # Log summary
            total_data_points = sum(
                len(ticker_data) for ticker_data in all_market_data.values()
            )
            self._log(
                "info",
                f"Fetched {total_data_points} total market data points for {len(tickers)} tickers from DynamoDB",
            )

            return all_market_data

        except Exception as e:
            self._log("error", f"Failed to fetch market data from DynamoDB: {e}")
            return {}

    def create_historical_snapshots_for_synthetic_portfolio(
        self,
        synthetic_portfolio_id: str,
        tickers: list[str],
        start_date: str,
        end_date: str,
    ) -> int:
        """
        Create historical snapshots for a synthetic portfolio using market data from DynamoDB.

        Args:
            synthetic_portfolio_id: ID of the synthetic portfolio
            tickers: List of stock tickers to fetch data for
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)

        Returns:
            Number of snapshots created
        """
        try:
            self._log(
                "info",
                f"Fetching market data for {len(tickers)} tickers from {start_date} to {end_date}",
            )

            # Fetch market data from DynamoDB market service
            all_market_data = self._fetch_market_data_from_dynamodb(
                tickers, start_date, end_date
            )

            if not all_market_data:
                self._log(
                    "warning",
                    "No market data found for the specified tickers and date range",
                )
                return 0

            # Get all unique trading dates from market data
            all_trading_dates = set()
            for ticker_data in all_market_data.values():
                all_trading_dates.update(ticker_data.keys())

            # Filter dates within range and sort
            filtered_dates = [
                date for date in all_trading_dates if start_date <= date <= end_date
            ]
            sorted_trading_dates = sorted(filtered_dates)

            self._log(
                "info",
                f"Creating {len(sorted_trading_dates)} historical snapshots for {synthetic_portfolio_id}",
            )

            snapshots_created = 0

            # Create snapshots directly using DynamoDB data
            for trading_date in sorted_trading_dates:
                try:
                    # Create snapshot directly
                    snapshot_created = self._create_snapshot_for_date(
                        synthetic_portfolio_id=synthetic_portfolio_id,
                        trading_date=trading_date,
                        all_market_data=all_market_data,
                    )

                    if snapshot_created:
                        snapshots_created += 1
                        self._log("info", f"Created snapshot for {trading_date}")
                    else:
                        self._log(
                            "warning", f"Failed to create snapshot for {trading_date}"
                        )

                except Exception as e:
                    self._log(
                        "warning", f"Error creating snapshot for {trading_date}: {e}"
                    )

            self._log(
                "info",
                f"Created {snapshots_created} historical snapshots for {synthetic_portfolio_id}",
            )
            return snapshots_created

        except Exception as e:
            self._log("error", f"Failed to create historical snapshots: {e}")
            return 0

    def create_historical_snapshots_for_synthetic_portfolio_auto(
        self, synthetic_portfolio_id: str, start_date: str, end_date: str
    ) -> int:
        """
        Create historical snapshots for a synthetic portfolio by automatically fetching tickers.

        Args:
            synthetic_portfolio_id: ID of the synthetic portfolio
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)

        Returns:
            Number of snapshots created
        """
        try:
            # Get synthetic portfolio to extract tickers
            portfolio_response = self.synthetic_portfolios_table.get_item(
                Key={"synthetic_portfolio_id": synthetic_portfolio_id}
            )

            if "Item" not in portfolio_response:
                msg = f"Synthetic portfolio {synthetic_portfolio_id} not found"
                raise ValueError(msg)

            from backend.shared.domain.synthetic_portfolio import SyntheticPortfolio

            synthetic_portfolio = SyntheticPortfolio.from_dynamodb_item(
                portfolio_response["Item"]
            )
            tickers = synthetic_portfolio.tickers

            self._log(
                "info",
                f"Auto-detected {len(tickers)} tickers for {synthetic_portfolio_id}: {tickers}",
            )

            # Call the main method with extracted tickers
            return self.create_historical_snapshots_for_synthetic_portfolio(
                synthetic_portfolio_id=synthetic_portfolio_id,
                tickers=tickers,
                start_date=start_date,
                end_date=end_date,
            )

        except Exception as e:
            self._log("error", f"Failed to create historical snapshots (auto): {e}")
            return 0

    def _create_snapshot_for_date(
        self,
        synthetic_portfolio_id: str,
        trading_date: str,
        all_market_data: dict[str, dict[str, float]],
    ) -> bool:
        """
        Create a single snapshot for a specific trading date using market data.

        Args:
            synthetic_portfolio_id: ID of the synthetic portfolio
            trading_date: Trading date (YYYY-MM-DD)
            all_market_data: Market data in format {ticker: {date: price}}

        Returns:
            True if snapshot was created successfully, False otherwise
        """
        try:
            # Get synthetic portfolio data
            portfolio_response = self.synthetic_portfolios_table.get_item(
                Key={"synthetic_portfolio_id": synthetic_portfolio_id}
            )

            if "Item" not in portfolio_response:
                self._log(
                    "error", f"Synthetic portfolio {synthetic_portfolio_id} not found"
                )
                return False

            from backend.shared.domain.synthetic_portfolio import SyntheticPortfolio

            synthetic_portfolio = SyntheticPortfolio.from_dynamodb_item(
                portfolio_response["Item"]
            )

            # Extract current prices for this trading date
            current_prices = {}
            for ticker in synthetic_portfolio.tickers:
                if (
                    ticker in all_market_data
                    and trading_date in all_market_data[ticker]
                ):
                    current_prices[ticker] = all_market_data[ticker][trading_date]

            # Skip if no market data available for this date
            if not current_prices:
                self._log("warning", f"No market data available for {trading_date}")
                return False

            # Get previous snapshots to determine if this is inception
            response = self.snapshots_table.query(
                KeyConditionExpression="synthetic_portfolio_id = :portfolio_id AND trading_date < :current_date",
                ExpressionAttributeValues={
                    ":portfolio_id": synthetic_portfolio_id,
                    ":current_date": trading_date,
                },
                ScanIndexForward=False,  # Most recent first
                Limit=1,
            )

            previous_snapshots = response.get("Items", [])
            is_inception = len(previous_snapshots) == 0

            # Calculate returns
            daily_return = 0.0
            cumulative_return = 0.0

            if not is_inception:
                # Calculate returns based on previous snapshot
                previous_snapshot = previous_snapshots[0]
                previous_cumulative_return = float(
                    previous_snapshot.get("cumulative_return", 0.0)
                )
                target_allocations = previous_snapshot.get(
                    "target_position_weights", {}
                )

                # Get previous prices
                previous_prices = {}
                current_date_str = trading_date

                for ticker in target_allocations:
                    if ticker in all_market_data:
                        # Get all available dates for this ticker before current date
                        available_dates = sorted(
                            [d for d in all_market_data[ticker] if d < current_date_str]
                        )
                        if available_dates:
                            previous_date = available_dates[-1]
                            previous_prices[ticker] = all_market_data[ticker][
                                previous_date
                            ]
                        else:
                            previous_prices[ticker] = current_prices.get(ticker, 0.0)

                # Calculate weighted daily return
                portfolio_daily_return = 0.0
                for ticker, target_allocation in target_allocations.items():
                    if ticker in current_prices and ticker in previous_prices:
                        current_price = current_prices[ticker]
                        previous_price = previous_prices[ticker]

                        if previous_price > 0:
                            stock_return = (
                                current_price - previous_price
                            ) / previous_price
                            weighted_return = float(target_allocation) * stock_return
                            portfolio_daily_return += weighted_return

                daily_return = portfolio_daily_return
                cumulative_return = (1 + previous_cumulative_return) * (
                    1 + daily_return
                ) - 1
            else:
                # Inception snapshot
                target_allocations = synthetic_portfolio.target_allocations

            # Calculate volatility
            volatility = self._calculate_volatility_from_snapshots(
                synthetic_portfolio_id, trading_date, daily_return
            )

            # Create snapshot
            snapshot = SyntheticPortfolioSnapshot(
                synthetic_portfolio_id=synthetic_portfolio.synthetic_portfolio_id,
                portfolio_id=synthetic_portfolio.portfolio_id,
                user_id=synthetic_portfolio.user_id,
                creation_method=synthetic_portfolio.creation_method,
                description=synthetic_portfolio.description,
                strategy_rationale=synthetic_portfolio.strategy_rationale,
                target_position_weights=target_allocations,
                trading_date=trading_date,
                daily_return=daily_return,
                cumulative_return=cumulative_return,
                volatility=volatility,
                created_date=synthetic_portfolio.created_date,
                last_updated=datetime.now(UTC),
            )

            # Store snapshot in DynamoDB
            serializer = DynamoDBSerializer()
            snapshot_item = snapshot.to_dynamodb_item()
            snapshot_item = serializer.convert_floats_to_decimal(snapshot_item)
            self.snapshots_table.put_item(Item=snapshot_item)

            return True

        except Exception as e:
            self._log("error", f"Failed to create snapshot for {trading_date}: {e}")
            return False

    def update_synthetic_portfolio_returns(
        self, synthetic_portfolio_id: str, daily_return: float, cumulative_return: float
    ) -> None:
        """
        Update the synthetic portfolio's return fields in DynamoDB.

        Args:
            synthetic_portfolio_id: ID of the synthetic portfolio to update
            daily_return: Latest daily return
            cumulative_return: Latest cumulative return
        """
        try:
            # Update the synthetic portfolio record with latest returns
            self.synthetic_portfolios_table.update_item(
                Key={"synthetic_portfolio_id": synthetic_portfolio_id},
                UpdateExpression="SET daily_return = :dr, cumulative_return = :cr, last_updated = :lu",
                ExpressionAttributeValues={
                    ":dr": daily_return,
                    ":cr": cumulative_return,
                    ":lu": datetime.now(UTC).isoformat(),
                },
            )
            self._log(
                "info",
                f"Updated synthetic portfolio {synthetic_portfolio_id} returns: daily={daily_return:.4f}, cumulative={cumulative_return:.4f}",
            )
        except Exception as e:
            self._log("error", f"Failed to update synthetic portfolio returns: {e}")
            # Don't raise - this is not critical for snapshot creation

    def create_daily_snapshot(
        self,
        synthetic_portfolio: SyntheticPortfolio,
        market_data_service,
        trading_date: datetime | None = None,
    ) -> SyntheticPortfolioSnapshot:
        """
        Create a daily snapshot of synthetic portfolio performance using market data service.

        Args:
            synthetic_portfolio: The synthetic portfolio definition
            market_data_service: Service to fetch real market data
            trading_date: Trading date for the snapshot (defaults to today)

        Returns:
            SyntheticPortfolioSnapshot with calculated returns and metrics
        """
        if trading_date is None:
            trading_date = datetime.now(UTC).replace(
                hour=0, minute=0, second=0, microsecond=0
            )

        # Calculate returns using market data service
        daily_return = synthetic_portfolio.calculate_daily_return_from_market_data(
            market_data_service, trading_date.strftime("%Y-%m-%d")
        )

        # For cumulative return, calculate from inception date
        cumulative_return = (
            synthetic_portfolio.calculate_cumulative_return_from_market_data(
                market_data_service,
                synthetic_portfolio.created_date.strftime("%Y-%m-%d"),
                trading_date.strftime("%Y-%m-%d"),
            )
        )

        # Calculate volatility from historical snapshots (30-day rolling window)
        volatility = self._calculate_volatility_from_snapshots(
            synthetic_portfolio.synthetic_portfolio_id, trading_date, daily_return
        )

        return SyntheticPortfolioSnapshot(
            # Copy all fields from synthetic portfolio
            synthetic_portfolio_id=synthetic_portfolio.synthetic_portfolio_id,
            portfolio_id=synthetic_portfolio.portfolio_id,
            user_id=synthetic_portfolio.user_id,
            creation_method=synthetic_portfolio.creation_method,
            description=synthetic_portfolio.description,
            strategy_rationale=synthetic_portfolio.strategy_rationale,
            target_position_weights=synthetic_portfolio.target_allocations,
            # Snapshot-specific fields
            trading_date=trading_date,
            daily_return=daily_return,
            cumulative_return=cumulative_return,
            volatility=volatility,
            # Timestamps
            created_date=synthetic_portfolio.created_date,
            last_updated=datetime.now(UTC),
        )

    def calculate_cumulative_return(
        self, snapshots: list[SyntheticPortfolioSnapshot]
    ) -> float:
        """
        Calculate cumulative return from a series of daily snapshots.

        Args:
            snapshots: List of snapshots in chronological order

        Returns:
            Cumulative return as a decimal (e.g., 0.15 for 15%)
        """
        if not snapshots:
            return 0.0

        # Use compound return formula: (1 + r1) * (1 + r2) * ... - 1
        cumulative_factor = 1.0
        for snapshot in snapshots:
            cumulative_factor *= 1.0 + snapshot.daily_return

        return cumulative_factor - 1.0

    def update_snapshot_cumulative_returns(
        self, snapshots: list[SyntheticPortfolioSnapshot]
    ) -> list[SyntheticPortfolioSnapshot]:
        """
        Update cumulative returns for a series of snapshots in chronological order.

        Args:
            snapshots: List of snapshots in chronological order

        Returns:
            Updated list of snapshots with corrected cumulative returns
        """
        if not snapshots:
            return snapshots

        # Sort snapshots by trading date to ensure chronological order
        sorted_snapshots = sorted(snapshots, key=lambda s: s.trading_date)

        # Calculate cumulative returns
        cumulative_factor = 1.0
        updated_snapshots = []

        for snapshot in sorted_snapshots:
            # Update cumulative factor
            cumulative_factor *= 1.0 + snapshot.daily_return
            cumulative_return = cumulative_factor - 1.0

            # Create updated snapshot with corrected cumulative return
            updated_snapshot = SyntheticPortfolioSnapshot(
                synthetic_portfolio_id=snapshot.synthetic_portfolio_id,
                portfolio_id=snapshot.portfolio_id,
                user_id=snapshot.user_id,
                creation_method=snapshot.creation_method,
                description=snapshot.description,
                strategy_rationale=snapshot.strategy_rationale,
                target_position_weights=snapshot.target_position_weights,
                trading_date=snapshot.trading_date,
                daily_return=snapshot.daily_return,
                cumulative_return=cumulative_return,  # Updated cumulative return
                volatility=snapshot.volatility,
                created_date=snapshot.created_date,
                last_updated=datetime.now(UTC),
            )

            updated_snapshots.append(updated_snapshot)

        self._log(
            "info", f"Updated cumulative returns for {len(updated_snapshots)} snapshots"
        )
        return updated_snapshots

    def calculate_tracking_error(
        self,
        synthetic_snapshots: list[SyntheticPortfolioSnapshot],
        benchmark_snapshots: list[SyntheticPortfolioSnapshot],
    ) -> float:
        """
        Calculate tracking error between synthetic portfolio and benchmark.

        Args:
            synthetic_snapshots: Synthetic portfolio snapshots
            benchmark_snapshots: Benchmark portfolio snapshots

        Returns:
            Tracking error (standard deviation of return differences)
        """
        if len(synthetic_snapshots) != len(benchmark_snapshots):
            msg = "Snapshot lists must have the same length"
            raise ValueError(msg)

        if len(synthetic_snapshots) < 2:
            return 0.0

        # Calculate daily return differences
        return_differences = []
        for synth_snap, bench_snap in zip(
            synthetic_snapshots, benchmark_snapshots, strict=False
        ):
            diff = synth_snap.daily_return - bench_snap.daily_return
            return_differences.append(diff)

        # Calculate standard deviation
        import statistics

        return statistics.stdev(return_differences)

    # Factory Integration Methods - showing Factory → Service flow

    def create_and_snapshot_equal_weighted(
        self,
        portfolio_id: str,
        user_id: str,
        tickers: list[str],
        market_data_service,
        trading_date: datetime | None = None,
    ) -> tuple[SyntheticPortfolio, SyntheticPortfolioSnapshot]:
        """
        Factory → Service integration: Create equal weighted portfolio and immediate snapshot.

        Returns:
            Tuple of (SyntheticPortfolio, SyntheticPortfolioSnapshot)
        """
        # Factory creates the portfolio definition
        synthetic_portfolio = self.factory.create_equal_weighted(
            portfolio_id=portfolio_id, user_id=user_id, tickers=tickers
        )

        # Service processes the snapshot
        snapshot = self.create_daily_snapshot(
            synthetic_portfolio=synthetic_portfolio,
            market_data_service=market_data_service,
            trading_date=trading_date,
        )

        return synthetic_portfolio, snapshot

    def create_and_snapshot_market_cap_weighted(
        self,
        portfolio_id: str,
        user_id: str,
        ticker_market_caps: dict[str, float],
        market_data_service,
        trading_date: datetime | None = None,
    ) -> tuple[SyntheticPortfolio, SyntheticPortfolioSnapshot]:
        """
        Factory → Service integration: Create market cap weighted portfolio and immediate snapshot.

        Returns:
            Tuple of (SyntheticPortfolio, SyntheticPortfolioSnapshot)
        """
        # Factory creates the portfolio definition
        synthetic_portfolio = self.factory.create_market_cap_weighted(
            portfolio_id=portfolio_id,
            user_id=user_id,
            ticker_market_caps=ticker_market_caps,
        )

        # Service processes the snapshot
        snapshot = self.create_daily_snapshot(
            synthetic_portfolio=synthetic_portfolio,
            market_data_service=market_data_service,
            trading_date=trading_date,
        )

        return synthetic_portfolio, snapshot
