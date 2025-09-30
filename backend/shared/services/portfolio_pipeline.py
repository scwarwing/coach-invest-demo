"""
Portfolio Pipeline Service for AWS Lambda functions.

This service constructs portfolio snapshots from position snapshots, calculating:
- Portfolio-level financial metrics (cash balance, total market value, etc.)
- Portfolio-level gain/loss tracking (realized/unrealized)
- Portfolio-level performance metrics (daily/cumulative returns)
- Active weight analytics (active share, tracking error, information ratio)
- Risk metrics and benchmark comparisons

The pipeline reads position snapshots from DynamoDB and aggregates them into
portfolio snapshots, storing the results in a separate portfolio snapshot table.
"""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

try:
    from backend.shared.domain.portfolio import Portfolio, Position
    from backend.shared.domain.value_objects import TransactionType
    from backend.shared.utils.dynamodb_utils import paginated_query, paginated_scan
    from backend.shared.utils.error_handling import LambdaError
    from backend.shared.utils.logging_utils import LambdaLogger
    from backend.shared.utils.modified_dietz import (
        CashFlow,
        ModifiedDietzCalculator,
        ReturnCalculation,
    )
except (ImportError, ValueError):
    # Fallback for Lambda layer imports (ValueError for relative import issues)
    from dynamodb_utils import paginated_query
    from error_handling import LambdaError
    from logging_utils import LambdaLogger
    from modified_dietz import CashFlow, ModifiedDietzCalculator
    from portfolio import Portfolio, Position
    from value_objects import TransactionType


class PortfolioPipeline:
    """
    Portfolio pipeline for constructing portfolio snapshots from position data.

    This pipeline:
    1. Reads position snapshots from DynamoDB for a given portfolio and date range
    2. Aggregates position data into portfolio-level metrics
    3. Calculates portfolio performance metrics (returns, gains/losses)
    4. Computes active weight analytics vs benchmark
    5. Calculates risk metrics (tracking error, information ratio)
    6. Stores portfolio snapshots in DynamoDB
    """

    def __init__(self, logger=None) -> None:
        """
        Initialize the portfolio pipeline.

        Args:
            logger: Optional logger instance
        """
        self.logger = logger or LambdaLogger("portfolio-pipeline")

        # Initialize DynamoDB resources
        self.dynamodb = boto3.resource("dynamodb")
        self.position_snapshots_table = self.dynamodb.Table(
            "llm-investing-coach-dev-position-snapshots"
        )  # Updated table name
        self.portfolio_snapshots_table = self.dynamodb.Table(
            "llm-investing-coach-dev-portfolio-snapshots"
        )  # Historical snapshots
        self.portfolios_table = self.dynamodb.Table(
            "llm-investing-coach-dev-portfolios"
        )  # Latest snapshots
        self.synthetic_portfolio_snapshots_table = self.dynamodb.Table(
            "llm-investing-coach-dev-synthetic-portfolio-snapshots"
        )  # Updated table name

        self._log("info", "Portfolio pipeline initialized")

    def _log(self, level: str, message: str, **kwargs) -> None:
        """Internal logging method."""
        if self.logger:
            getattr(self.logger, level)(message, **kwargs)

    def _get_portfolio_name(self, portfolio_id: str, user_id: str) -> str:
        """
        Get portfolio name from metadata.

        Args:
            portfolio_id: Portfolio identifier
            user_id: User identifier

        Returns:
            Portfolio name or default name if not found
        """
        try:
            # Try to get portfolio metadata from a portfolios table
            portfolios_table = self.dynamodb.Table("llm-investing-coach-dev-portfolios")

            response = portfolios_table.get_item(
                Key={"user_id": user_id, "portfolio_id": portfolio_id}
            )

            item = response.get("Item")
            if item and "name" in item:
                return item["name"]

        except ClientError as e:
            # Table might not exist or item not found
            self._log("debug", f"Could not retrieve portfolio name: {e}")
        except Exception as e:
            self._log("warning", f"Error retrieving portfolio name: {e}")

        # Fallback to default name
        return f"Portfolio {portfolio_id}"

    def process_portfolio_snapshots(
        self,
        portfolio_id: str,
        user_id: str,
        start_date: str,
        end_date: str,
        synthetic_portfolio_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Process portfolio snapshots for a given date range.

        Args:
            portfolio_id: Portfolio identifier
            user_id: User identifier
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            synthetic_portfolio_id: Optional synthetic portfolio ID for benchmark linking

        Returns:
            Processing results dictionary
        """
        try:
            self._log(
                "info",
                f"Processing portfolio snapshots for {portfolio_id} from {start_date} to {end_date}",
            )

            # Step 1: Load position snapshots for the date range
            position_snapshots = self._load_position_snapshots(
                portfolio_id, start_date, end_date
            )
            self._log("info", f"Loaded {len(position_snapshots)} position snapshots")

            # Step 2: Group position snapshots by date
            positions_by_date = self._group_positions_by_date(position_snapshots)
            self._log(
                "info",
                f"Grouped positions across {len(positions_by_date)} trading dates",
            )

            # Step 3: Load cash balance history
            cash_balances = self._calculate_cash_balances(
                portfolio_id, positions_by_date
            )

            # Step 4: Generate portfolio snapshots
            portfolio_snapshots = self._generate_portfolio_snapshots(
                portfolio_id,
                user_id,
                positions_by_date,
                cash_balances,
                synthetic_portfolio_id,
            )
            self._log(
                "info", f"Generated {len(portfolio_snapshots)} portfolio snapshots"
            )

            # Step 5: Calculate performance metrics
            portfolio_snapshots = self._calculate_performance_metrics(
                portfolio_snapshots
            )

            # Step 6: Calculate active weight analytics
            portfolio_snapshots = self._calculate_active_analytics(portfolio_snapshots)

            # Step 7: Persist portfolio snapshots (includes updating main portfolios table)
            persistence_results = self._persist_portfolio_snapshots(portfolio_snapshots)

            return {
                "status": "success",
                "portfolio_id": portfolio_id,
                "user_id": user_id,
                "processing_timestamp": datetime.now(UTC).isoformat(),
                "date_range": f"{start_date} to {end_date}",
                "position_snapshots_loaded": len(position_snapshots),
                "portfolio_snapshots": {
                    "generated_count": len(portfolio_snapshots),
                    "persisted_count": persistence_results["success_count"],
                    "failed_count": persistence_results["error_count"],
                },
            }

        except Exception as e:
            self._log("error", f"Portfolio pipeline processing failed: {e}")
            msg = f"Portfolio pipeline processing failed: {e!s}"
            raise LambdaError(msg)

    def _load_position_snapshots(
        self, portfolio_id: str, start_date: str, end_date: str
    ) -> list[dict[str, Any]]:
        """
        Load position snapshots from DynamoDB for the given portfolio and date range.

        Args:
            portfolio_id: Portfolio identifier
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format

        Returns:
            List of position snapshot items
        """
        try:
            # Query position snapshots using the portfolio-date-index GSI
            # The table schema has:
            # - Primary Key: portfolio_ticker_key (HASH) + trading_date (RANGE)
            # - GSI: portfolio-date-index with portfolio_id (HASH) + trading_date (RANGE)

            response = self.position_snapshots_table.query(
                IndexName="portfolio-date-index",
                KeyConditionExpression=Key("portfolio_id").eq(portfolio_id)
                & Key("trading_date").between(start_date, end_date),
            )

            items = response.get("Items", [])

            # Handle pagination
            while "LastEvaluatedKey" in response:
                response = self.position_snapshots_table.query(
                    IndexName="portfolio-date-index",
                    KeyConditionExpression=Key("portfolio_id").eq(portfolio_id)
                    & Key("trading_date").between(start_date, end_date),
                    ExclusiveStartKey=response["LastEvaluatedKey"],
                )
                items.extend(response.get("Items", []))

            self._log(
                "debug", f"Loaded {len(items)} position snapshots for {portfolio_id}"
            )
            return items

        except ClientError as e:
            self._log("error", f"Failed to load position snapshots: {e}")
            return []

    def _group_positions_by_date(
        self, position_snapshots: list[dict[str, Any]]
    ) -> dict[str, list[Position]]:
        """
        Group position snapshots by trading date.

        Args:
            position_snapshots: List of position snapshot items

        Returns:
            Dictionary of date -> list of Position objects
        """
        positions_by_date = {}

        for item in position_snapshots:
            trading_date = item.get("trading_date")
            if not trading_date:
                continue

            try:
                # Convert DynamoDB item to Position object
                position = Position.from_dynamodb_item(item)

                if trading_date not in positions_by_date:
                    positions_by_date[trading_date] = []

                positions_by_date[trading_date].append(position)

            except Exception as e:
                self._log("warning", f"Failed to parse position snapshot: {e}")
                continue

        return positions_by_date

    def _calculate_cash_balances(
        self, portfolio_id: str, positions_by_date: dict[str, list[Position]]
    ) -> dict[str, float]:
        """
        Calculate cash balances for each trading date using positions_by_date keys.

        This refactored implementation:
        1. Uses positions_by_date.keys() to get all trading dates (no timedelta needed)
        2. Loads all transactions once and sorts them
        3. Left joins transactions with trading dates
        4. Processes transactions chronologically to maintain running balance

        Args:
            portfolio_id: Portfolio identifier
            positions_by_date: Dictionary of date -> list of Position objects

        Returns:
            Dictionary of date -> cash balance for each trading date
        """
        try:
            # Get all trading dates from positions_by_date (already sorted)
            trading_dates = sorted(positions_by_date.keys())
            self._log(
                "debug",
                f"Processing cash balances for {len(trading_dates)} trading dates",
            )

            # Initialize transaction table and load all transactions using paginated query
            transactions_table = self.dynamodb.Table(
                "llm-investing-coach-dev-transaction"
            )
            end_date = max(trading_dates)

            self._log(
                "info",
                f"🔍 Loading transactions for portfolio {portfolio_id} up to {end_date}",
            )

            # Use paginated_query utility to load all transactions
            query_kwargs = {
                "IndexName": "PortfolioTimeIndex",
                "KeyConditionExpression": Key("portfolio_id").eq(portfolio_id)
                & Key("timestamp").lte(end_date + "T23:59:59Z"),
            }

            transactions = paginated_query(transactions_table, query_kwargs)
            self._log(
                "info",
                f"📊 Loaded {len(transactions)} total transactions from DynamoDB",
            )

            # Sort transactions by timestamp and create lookup by date
            transactions.sort(key=lambda t: t.get("timestamp", ""))
            transactions_by_date = {}

            # Track transaction types for logging
            transaction_type_counts = {}

            for transaction in transactions:
                tx_date = transaction.get("timestamp", "")[:10]  # Extract YYYY-MM-DD
                tx_type = transaction.get("transaction_type", "").lower()

                # Count transaction types
                transaction_type_counts[tx_type] = (
                    transaction_type_counts.get(tx_type, 0) + 1
                )

                if tx_date not in transactions_by_date:
                    transactions_by_date[tx_date] = []
                transactions_by_date[tx_date].append(transaction)

            # Log transaction type summary
            self._log("info", "📋 Transaction type summary:")
            for tx_type, count in transaction_type_counts.items():
                self._log("info", f"   💰 {tx_type}: {count} transactions")
                if tx_type == TransactionType.CASH_IN.value.lower():
                    self._log("info", f"   ✅ CASH_IN transactions detected: {count}")

            self._log(
                "info", f"📅 Transactions span {len(transactions_by_date)} unique dates"
            )

            # Initialize cash balance tracking
            cash_balances = {}
            running_balance = (
                0.0  # Start with zero, first deposit will set initial balance
            )

            # Loop through all trading dates (left join with transactions)
            for _i, trading_date in enumerate(trading_dates):
                previous_balance = running_balance
                transactions_processed = 0

                # Check if there are transactions for this trading date
                if trading_date in transactions_by_date:
                    self._log(
                        "debug",
                        f"📅 Processing {len(transactions_by_date[trading_date])} transactions for {trading_date}",
                    )

                    # Process all transactions for this date
                    for transaction in transactions_by_date[trading_date]:
                        try:
                            tx_type = transaction.get("transaction_type", "").lower()
                            price = float(transaction.get("price", 0))
                            shares = float(transaction.get("shares", 0))
                            amount = price * shares

                            # Log CASH_IN transactions specifically
                            if tx_type == TransactionType.CASH_IN.value:
                                self._log(
                                    "info",
                                    f"💰 CASH_IN transaction on {trading_date}: ${amount:.2f} (price: ${price:.2f}, shares: {shares:.2f})",
                                )

                            # Update cash balance based on transaction type (lines 309-323 logic)
                            if tx_type == TransactionType.CASH_IN.value:
                                running_balance += amount
                                self._log(
                                    "info",
                                    f"   ✅ Cash balance increased: ${previous_balance:.2f} → ${running_balance:.2f}",
                                )
                            elif tx_type == TransactionType.CASH_OUT.value:
                                # Don't allow withdrawals that would make cash balance negative
                                old_balance = running_balance
                                running_balance = max(0.0, running_balance - amount)
                                self._log(
                                    "info",
                                    f"   💸 CASH_OUT: ${old_balance:.2f} → ${running_balance:.2f} (withdrew ${amount:.2f})",
                                )
                            elif tx_type == TransactionType.BUY.value:
                                # Don't allow purchases that would make cash balance negative
                                old_balance = running_balance
                                running_balance = max(0.0, running_balance - amount)
                                self._log(
                                    "debug",
                                    f"   🛒 BUY: ${old_balance:.2f} → ${running_balance:.2f} (spent ${amount:.2f})",
                                )
                            elif tx_type == TransactionType.SELL.value:
                                running_balance += (
                                    amount  # Cash increases when selling stocks
                                )
                                self._log(
                                    "debug",
                                    f"   💵 SELL: ${previous_balance:.2f} → ${running_balance:.2f} (received ${amount:.2f})",
                                )
                            elif tx_type == TransactionType.DIVIDEND.value:
                                running_balance += amount  # Dividends increase cash
                                self._log(
                                    "debug",
                                    f"   📈 DIVIDEND: ${previous_balance:.2f} → ${running_balance:.2f} (received ${amount:.2f})",
                                )
                            else:
                                self._log(
                                    "warning",
                                    f"❓ Unknown transaction type: '{tx_type}', ignoring for cash balance calculation",
                                )

                            transactions_processed += 1

                        except (ValueError, KeyError) as e:
                            self._log(
                                "warning",
                                f"❌ Invalid transaction data on {trading_date}: {e}",
                            )
                            continue

                    if transactions_processed > 0:
                        self._log(
                            "info",
                            f"📊 {trading_date}: Processed {transactions_processed} transactions, balance: ${previous_balance:.2f} → ${running_balance:.2f}",
                        )
                else:
                    # No transactions for this date - keep previous balance
                    self._log(
                        "debug",
                        f"📅 {trading_date}: No transactions, maintaining balance: ${running_balance:.2f}",
                    )

                # Store balance for this trading date (whether transactions exist or not)
                cash_balances[trading_date] = running_balance

            # If no transactions found at all, all dates get zero balance
            if not transactions:
                self._log(
                    "info",
                    f"No transactions found for {portfolio_id}, using zero cash balance for all dates",
                )
                for trading_date in trading_dates:
                    cash_balances[trading_date] = 0.0

            self._log(
                "debug",
                f"Calculated cash balances for {len(cash_balances)} trading dates",
            )
            return cash_balances

        except Exception as e:
            self._log("error", f"Failed to calculate cash balances: {e}")
            # Fallback to zero cash balance for all trading dates
            cash_balances = {}
            for trading_date in positions_by_date:
                cash_balances[trading_date] = 0.0
            return cash_balances

    def _calculate_daily_cash_flows(
        self, portfolio_id: str, trading_date: str
    ) -> float:
        """
        Calculate net cash flows for a specific trading date.

        Cash flows include:
        - BUY transactions: negative cash flow (money out)
        - SELL transactions: positive cash flow (money in)
        - CASH_IN: positive cash flow (deposit)
        - CASH_OUT: negative cash flow (withdrawal)
        - DIVIDEND: positive cash flow (dividend received)

        Args:
            portfolio_id: Portfolio identifier
            trading_date: Trading date in YYYY-MM-DD format

        Returns:
            Net cash flow for the day (positive = money in, negative = money out)
        """
        try:
            transactions_table = self.dynamodb.Table(
                "llm-investing-coach-dev-transaction"
            )

            # Query transactions for this portfolio and date
            response = transactions_table.query(
                IndexName="PortfolioTimeIndex",
                KeyConditionExpression=Key("portfolio_id").eq(portfolio_id)
                & Key("timestamp").begins_with(trading_date),
            )

            transactions = response.get("Items", [])

            net_cash_flow = 0.0

            for transaction in transactions:
                try:
                    tx_type = transaction.get("transaction_type", "").lower()
                    amount = float(transaction.get("price", 0)) * float(
                        transaction.get("shares", 0)
                    )

                    # Calculate cash flow impact
                    if tx_type == TransactionType.CASH_IN:
                        net_cash_flow += amount  # Money coming in
                    elif tx_type == TransactionType.CASH_OUT:
                        net_cash_flow -= amount  # Money going out
                    elif tx_type == TransactionType.BUY:
                        net_cash_flow -= amount  # Money going out to buy stocks
                    elif tx_type == TransactionType.SELL:
                        net_cash_flow += amount  # Money coming in from selling stocks
                    elif tx_type == TransactionType.DIVIDEND:
                        net_cash_flow += amount  # Money coming in from dividends

                except (ValueError, KeyError) as e:
                    self._log(
                        "warning",
                        f"Invalid transaction data for cash flow calculation: {e}",
                    )
                    continue

            self._log(
                "debug",
                f"Daily cash flows for {portfolio_id} on {trading_date}: ${net_cash_flow:.2f} ({len(transactions)} transactions)",
            )

            return net_cash_flow

        except Exception as e:
            self._log("error", f"Failed to calculate daily cash flows: {e}")
            return 0.0  # Fallback to no cash flows

    def _generate_portfolio_snapshots(
        self,
        portfolio_id: str,
        user_id: str,
        positions_by_date: dict[str, list[Position]],
        cash_balances: dict[str, float],
        synthetic_portfolio_id: str | None = None,
    ) -> list[Portfolio]:
        """
        Generate portfolio snapshots from position data.

        Args:
            portfolio_id: Portfolio identifier
            user_id: User identifier
            positions_by_date: Dictionary of date -> list of Position objects
            cash_balances: Dictionary of date -> cash balance
            synthetic_portfolio_id: Optional synthetic portfolio ID for benchmark linking

        Returns:
            List of Portfolio objects
        """
        portfolio_snapshots = []

        for date_str, positions in positions_by_date.items():
            try:
                # Create portfolio snapshot for this date
                trading_date = (
                    datetime.strptime(date_str, "%Y-%m-%d")
                    .replace(tzinfo=UTC)
                    .replace(tzinfo=UTC)
                )
                cash_balance = cash_balances.get(date_str, 0.0)

                # Get portfolio name from metadata
                portfolio_name = self._get_portfolio_name(portfolio_id, user_id)

                # Create portfolio object
                portfolio = Portfolio(
                    portfolio_id=portfolio_id,
                    user_id=user_id,
                    name=portfolio_name,
                    trading_date=trading_date,
                    cash_balance=cash_balance,
                    synthetic_portfolio_id=synthetic_portfolio_id,
                )

                # Debug logging
                self._log(
                    "info",
                    f"Created portfolio with synthetic_portfolio_id: {portfolio.synthetic_portfolio_id}",
                )

                # Add positions (for computation only - not stored in DynamoDB)
                portfolio.positions = {pos.ticker: pos for pos in positions}

                # Compute portfolio-level metrics from positions
                portfolio.compute_from_positions()

                # Debug logging after compute_from_positions
                self._log(
                    "info",
                    f"After compute_from_positions - synthetic_portfolio_id: {portfolio.synthetic_portfolio_id}",
                )

                portfolio_snapshots.append(portfolio)

            except Exception as e:
                self._log(
                    "error",
                    f"Failed to generate portfolio snapshot for {date_str}: {e}",
                )
                continue

        return portfolio_snapshots

    def _calculate_performance_metrics(
        self, portfolio_snapshots: list[Portfolio]
    ) -> list[Portfolio]:
        """
        Calculate performance metrics for portfolio snapshots using Modified Dietz method.

        Portfolio metrics are calculated using:
        - Daily return: Modified Dietz method accounting for cash flows
        - Cumulative return: compound of daily returns over time
        - All other metrics: aggregated from position-level data

        Args:
            portfolio_snapshots: List of Portfolio objects

        Returns:
            Updated list of Portfolio objects with performance metrics
        """
        if not portfolio_snapshots:
            return portfolio_snapshots

        # Sort by trading date
        portfolio_snapshots.sort(key=lambda p: p.trading_date)

        # Calculate performance metrics for each snapshot
        for i, portfolio in enumerate(portfolio_snapshots):
            try:
                # Calculate daily return using Modified Dietz method
                if i == 0:
                    # For the first snapshot, there's no previous day to compare against
                    portfolio.daily_return = 0.0
                    self._log(
                        "info",
                        f"📊 First day return for {portfolio.portfolio_id} on {portfolio.trading_date.strftime('%Y-%m-%d')}: {portfolio.daily_return:.6f} (0.00% - first day)",
                    )
                else:
                    # Use Modified Dietz method with previous day data
                    prev_portfolio = portfolio_snapshots[i - 1]
                    portfolio.daily_return = (
                        self._calculate_portfolio_daily_return_modified_dietz(
                            portfolio, prev_portfolio
                        )
                    )
                    self._log(
                        "info",
                        f"📊 Daily return for {portfolio.portfolio_id} on {portfolio.trading_date.strftime('%Y-%m-%d')}: {portfolio.daily_return:.6f} ({portfolio.daily_return * 100:.2f}%)",
                    )

                # Flag extreme returns at the main level too
                if abs(portfolio.daily_return) > 0.5:
                    self._log(
                        "error",
                        f"🚨 PORTFOLIO LEVEL EXTREME RETURN: {portfolio.portfolio_id} on {portfolio.trading_date.strftime('%Y-%m-%d')} = {portfolio.daily_return:.6f} ({portfolio.daily_return * 100:.2f}%)",
                    )

                # Calculate cumulative return
                if i == 0:
                    portfolio.cumulative_return = portfolio.daily_return
                else:
                    prev_portfolio = portfolio_snapshots[i - 1]
                    # Compound the returns: (1 + prev_cum) * (1 + daily) - 1
                    portfolio.cumulative_return = (
                        1 + prev_portfolio.cumulative_return
                    ) * (1 + portfolio.daily_return) - 1

                # Aggregate other metrics from positions
                self._aggregate_position_metrics(portfolio)

            except Exception as e:
                self._log(
                    "error",
                    f"Failed to calculate performance metrics for {portfolio.trading_date}: {e}",
                )
                # Set to zero instead of magic defaults
                portfolio.daily_return = 0.0
                portfolio.cumulative_return = (
                    0.0 if i == 0 else portfolio_snapshots[i - 1].cumulative_return
                )

        return portfolio_snapshots

    def _calculate_portfolio_daily_return(self, portfolio: Portfolio) -> float:
        """
        Calculate portfolio daily return using the Modified Dietz method.

        The Modified Dietz method formula:
        R = (EMV - BMV - NCF) / (BMV + Σ(CFᵢ × Wᵢ))

        Where:
        - R = Daily portfolio return
        - EMV = Ending Market Value (total portfolio value at end of day, including cash)
        - BMV = Beginning Market Value (total portfolio value at start of day, including cash)
        - NCF = Net Cash Flow (sum of all external cash flows during the day)
        - CFᵢ = Individual cash flow
        - Wᵢ = Weight of each cash flow (for daily returns, typically 0 for end-of-day flows)

        Args:
            portfolio: Portfolio object with positions and cash balance

        Returns:
            Portfolio daily return using Modified Dietz method
        """
        try:
            # For this implementation, we'll calculate return based on market value changes
            # since we don't have access to previous day's portfolio data in this context

            # EMV = Ending Market Value (current total portfolio value including cash)
            emv = portfolio.total_market_value  # This includes cash balance

            # For daily return calculation, we need to estimate BMV (Beginning Market Value)
            # We can derive this from position-level data and cash flows

            # Calculate total invested amount (this represents the cost basis)

            # Calculate net cash flows from transactions for this day
            net_cash_flow = self._calculate_daily_cash_flows(
                portfolio.portfolio_id, portfolio.trading_date.strftime("%Y-%m-%d")
            )

            # For positions, calculate the contribution to daily return
            if not hasattr(portfolio, "positions") or not portfolio.positions:
                return 0.0

            # Calculate BMV by working backwards from current positions
            # BMV = sum of (shares × previous_day_price) + cash_balance
            bmv = 0.0
            total_position_return_contribution = 0.0

            for ticker, position in portfolio.positions.items():
                try:
                    current_value = position.shares * position.current_price
                    position_daily_return = getattr(position, "daily_return", 0.0)

                    # Calculate previous day value: current_value / (1 + daily_return)
                    if position_daily_return != -1.0:  # Avoid division by zero
                        previous_value = current_value / (1 + position_daily_return)
                    else:
                        previous_value = current_value  # Fallback if return is -100%

                    bmv += previous_value
                    total_position_return_contribution += (
                        current_value * position_daily_return
                    )

                except Exception as e:
                    self._log(
                        "warning",
                        f"Failed to include position {ticker} in daily return calculation: {e}",
                    )
                    continue

            # Add cash balance to both BMV and EMV (assuming cash doesn't change much daily)
            bmv += portfolio.cash_balance
            # EMV already includes cash balance in total_market_value

            # Apply Modified Dietz formula
            # For daily returns with end-of-day cash flows, Wᵢ = 0, so denominator is just BMV
            if bmv > 0:
                # Simplified Modified Dietz: R = (EMV - BMV - NCF) / BMV
                portfolio_daily_return = (emv - bmv - net_cash_flow) / bmv

                # Sanity check: if BMV is very small, the calculation might be unreliable
                if bmv < 1.0:  # Less than $1
                    self._log(
                        "warning",
                        f"⚠️  Very small BMV detected: ${bmv:.2f} - daily return calculation may be unreliable",
                    )

                # Cap extreme returns that are likely calculation errors
                if abs(portfolio_daily_return) > 10.0:  # Cap at 1000% daily return
                    self._log(
                        "error",
                        f"🚨 CAPPING EXTREME RETURN: {portfolio_daily_return:.6f} -> 0.0 (likely calculation error)",
                    )
                    portfolio_daily_return = 0.0

            else:
                # Fallback to weighted average of position returns if BMV is zero
                total_market_value = sum(
                    pos.shares * pos.current_price
                    for pos in portfolio.positions.values()
                )
                if total_market_value > 0:
                    portfolio_daily_return = (
                        total_position_return_contribution / total_market_value
                    )
                else:
                    portfolio_daily_return = 0.0

            # Enhanced logging for extreme returns
            if abs(portfolio_daily_return) > 0.5:  # Flag returns > 50%
                self._log(
                    "error",
                    f"🚨 EXTREME DAILY RETURN DETECTED: {portfolio_daily_return:.6f} ({portfolio_daily_return * 100:.2f}%)",
                )
                self._log("error", f"   📊 EMV (End Market Value): ${emv:.2f}")
                self._log("error", f"   📊 BMV (Begin Market Value): ${bmv:.2f}")
                self._log("error", f"   📊 NCF (Net Cash Flow): ${net_cash_flow:.2f}")
                self._log(
                    "error",
                    f"   📊 Formula: ({emv:.2f} - {bmv:.2f} - {net_cash_flow:.2f}) / {bmv:.2f} = {portfolio_daily_return:.6f}",
                )
                self._log(
                    "error", f"   📊 Portfolio positions: {len(portfolio.positions)}"
                )
                self._log("error", f"   📊 Cash balance: ${portfolio.cash_balance:.2f}")
                self._log(
                    "error",
                    f"   📊 Total market value: ${portfolio.total_market_value:.2f}",
                )

                # Log individual position contributions
                for ticker, position in portfolio.positions.items():
                    pos_return = getattr(position, "daily_return", 0.0)
                    pos_value = position.shares * position.current_price
                    self._log(
                        "error",
                        f"   📈 {ticker}: {position.shares:.2f} shares @ ${position.current_price:.2f} = ${pos_value:.2f}, daily_return={pos_return:.6f}",
                    )
            else:
                self._log(
                    "debug",
                    f"Modified Dietz daily return: EMV={emv:.2f}, BMV={bmv:.2f}, NCF={net_cash_flow:.2f}, Return={portfolio_daily_return:.6f}",
                )

            return portfolio_daily_return

        except Exception as e:
            self._log(
                "error",
                f"Failed to calculate portfolio daily return using Modified Dietz: {e}",
            )
            return 0.0

    def _calculate_portfolio_daily_return_modified_dietz(
        self, current_portfolio: Portfolio, previous_portfolio: Portfolio
    ) -> float:
        """
        Calculate portfolio daily return using the optimized Modified Dietz method utility.

        This method now uses the shared ModifiedDietzCalculator utility for
        consistent and efficient calculation across position and portfolio levels.

        Args:
            current_portfolio: Current day portfolio snapshot
            previous_portfolio: Previous day portfolio snapshot

        Returns:
            Portfolio daily return using Modified Dietz method
        """
        try:
            # Initialize the Modified Dietz calculator if not already done
            if not hasattr(self, "_dietz_calculator"):
                self._dietz_calculator = ModifiedDietzCalculator(
                    end_of_day_assumption=True
                )

            # Extract market values
            current_value = float(current_portfolio.total_market_value)
            previous_value = float(previous_portfolio.total_market_value)

            # Calculate net cash flow (change in cash balance)
            cash_flow_amount = float(current_portfolio.cash_balance) - float(
                previous_portfolio.cash_balance
            )

            # Create cash flow object
            cash_flows = []
            if cash_flow_amount != 0:
                cash_flows.append(
                    CashFlow(
                        date=current_portfolio.trading_date.date(),
                        amount=cash_flow_amount,
                        weight=0.0,  # End-of-day assumption
                    )
                )

            # Use the optimized Modified Dietz calculator
            daily_return = self._dietz_calculator._calculate_single_day_return(
                current_date=current_portfolio.trading_date.date(),
                previous_date=previous_portfolio.trading_date.date(),
                current_value=current_value,
                previous_value=previous_value,
                cash_flows=cash_flows,
            )

            self._log(
                "debug",
                f"Modified Dietz return: EMV={current_value:.2f}, BMV={previous_value:.2f}, NCF={cash_flow_amount:.2f}, Return={daily_return:.6f}",
            )

            return daily_return

        except Exception as e:
            self._log(
                "error", f"Failed to calculate Modified Dietz portfolio return: {e}"
            )
            return 0.0

    def _aggregate_position_metrics(self, portfolio: Portfolio) -> None:
        """
        Aggregate position-level metrics to portfolio level.

        This method sums up various metrics from individual positions:
        - Active return contributions
        - Risk contributions
        - Other position-level analytics

        Args:
            portfolio: Portfolio object to update with aggregated metrics
        """
        try:
            if not hasattr(portfolio, "positions") or not portfolio.positions:
                return

            # Initialize aggregation variables
            total_active_return_contribution = 0.0
            total_active_risk_contribution = 0.0
            position_count = 0

            for ticker, position in portfolio.positions.items():
                try:
                    # Aggregate active return contributions
                    if hasattr(position, "active_return_contribution"):
                        total_active_return_contribution += (
                            position.active_return_contribution
                        )

                    # Aggregate active risk contributions
                    if hasattr(position, "active_risk_contribution"):
                        total_active_risk_contribution += (
                            position.active_risk_contribution
                        )

                    position_count += 1

                except Exception as e:
                    self._log(
                        "warning",
                        f"Failed to aggregate metrics for position {ticker}: {e}",
                    )
                    continue

            # Set aggregated metrics on portfolio
            # These are sums of position contributions, not averages
            if hasattr(portfolio, "total_active_return_contribution"):
                portfolio.total_active_return_contribution = (
                    total_active_return_contribution
                )

            if hasattr(portfolio, "total_active_risk_contribution"):
                portfolio.total_active_risk_contribution = (
                    total_active_risk_contribution
                )

            self._log("debug", f"Aggregated metrics from {position_count} positions")

        except Exception as e:
            self._log("error", f"Failed to aggregate position metrics: {e}")

    def _calculate_active_analytics(
        self, portfolio_snapshots: list[Portfolio]
    ) -> list[Portfolio]:
        """
        Calculate active weight analytics for portfolio snapshots.

        This implementation:
        1. Loads benchmark/synthetic portfolio data for comparison
        2. Calculates active weights vs benchmark
        3. Computes tracking error using portfolio vs benchmark returns
        4. Calculates information ratio (active return / tracking error)
        5. Determines active share (sum of absolute active weights / 2)

        Args:
            portfolio_snapshots: List of Portfolio objects

        Returns:
            Updated list of Portfolio objects with active analytics
        """
        if not portfolio_snapshots:
            return portfolio_snapshots

        # Sort by trading date for time series calculations
        portfolio_snapshots.sort(key=lambda p: p.trading_date)

        for i, portfolio in enumerate(portfolio_snapshots):
            try:
                # Get benchmark data for this date
                benchmark_data = self._get_benchmark_data(
                    portfolio.portfolio_id, portfolio.trading_date.strftime("%Y-%m-%d")
                )

                # Debug logging
                self._log(
                    "info",
                    f"Benchmark data lookup for {portfolio.portfolio_id} on {portfolio.trading_date.strftime('%Y-%m-%d')}: {benchmark_data is not None}",
                )
                if benchmark_data:
                    self._log(
                        "info",
                        f"Benchmark data synthetic_portfolio_id: {benchmark_data.get('synthetic_portfolio_id')}",
                    )
                else:
                    self._log(
                        "warning",
                        f"No benchmark data found for {portfolio.portfolio_id} on {portfolio.trading_date.strftime('%Y-%m-%d')}",
                    )

                if benchmark_data:
                    # Calculate active weights
                    portfolio.active_weight = self._calculate_active_weight(
                        portfolio, benchmark_data
                    )

                    # Calculate active cumulative return vs benchmark
                    portfolio.active_cumulative_return = (
                        self._calculate_active_cumulative_return(
                            portfolio, benchmark_data
                        )
                    )

                    # Set synthetic portfolio ID for reference
                    portfolio.synthetic_portfolio_id = benchmark_data.get(
                        "synthetic_portfolio_id"
                    )

                # Calculate tracking error using rolling window
                if i >= 29:  # Need at least 30 data points
                    portfolio.tracking_error = self._calculate_tracking_error(
                        portfolio_snapshots[i - 29 : i + 1], benchmark_data
                    )
                else:
                    portfolio.tracking_error = 0.0

                # Calculate information ratio
                if portfolio.tracking_error > 0:
                    portfolio.information_ratio = (
                        portfolio.active_cumulative_return / portfolio.tracking_error
                    )
                else:
                    portfolio.information_ratio = 0.0

            except Exception as e:
                self._log(
                    "warning",
                    f"Failed to calculate active analytics for {portfolio.trading_date}: {e}",
                )
                # Set default values - try to calculate from positions if possible
                portfolio.active_weight = (
                    self._calculate_active_weight_from_positions_only(portfolio)
                )
                portfolio.active_cumulative_return = 0.0
                portfolio.tracking_error = 0.0
                portfolio.information_ratio = 0.0
                portfolio.synthetic_portfolio_id = None

        return portfolio_snapshots

    def _calculate_active_weight_from_positions_only(
        self, portfolio: Portfolio
    ) -> float:
        """
        Calculate active weight from positions when no benchmark data is available.

        This method sums up the active weights from individual positions,
        or calculates a proxy based on position weights if active weights aren't available.

        Args:
            portfolio: Portfolio object with positions

        Returns:
            Portfolio active weight
        """
        try:
            if not hasattr(portfolio, "positions") or not portfolio.positions:
                return 0.0

            total_active_weight = 0.0

            for ticker, position in portfolio.positions.items():
                try:
                    # If position has active_weight, use it
                    if (
                        hasattr(position, "active_weight")
                        and position.active_weight is not None
                    ):
                        total_active_weight += position.active_weight
                    else:
                        # Fallback: use portfolio weight as proxy for active weight
                        # This assumes equal-weighted benchmark (1/N for each position)
                        position_weight = (
                            position.portfolio_weight
                            if hasattr(position, "portfolio_weight")
                            else 0.0
                        )
                        equal_weight = (
                            1.0 / len(portfolio.positions)
                            if len(portfolio.positions) > 0
                            else 0.0
                        )
                        active_weight = position_weight - equal_weight
                        total_active_weight += active_weight

                except Exception as e:
                    self._log(
                        "debug",
                        f"Could not calculate active weight for position {ticker}: {e}",
                    )
                    continue

            return total_active_weight

        except Exception as e:
            self._log(
                "warning", f"Failed to calculate active weight from positions: {e}"
            )
            return 0.0

    def _get_benchmark_data(
        self, portfolio_id: str, trading_date: str
    ) -> dict[str, Any] | None:
        """
        Get benchmark/synthetic portfolio data for comparison.

        Args:
            portfolio_id: Portfolio identifier
            trading_date: Trading date in YYYY-MM-DD format

        Returns:
            Benchmark data dictionary or None if not found
        """
        try:
            # Debug logging
            self._log(
                "info",
                f"Querying benchmark data for portfolio_id: {portfolio_id}, trading_date: {trading_date}",
            )

            # Query synthetic portfolio snapshots for benchmark
            response = self.synthetic_portfolio_snapshots_table.query(
                IndexName="PortfolioSnapshotsIndex",  # Correct GSI name
                KeyConditionExpression=Key("portfolio_id").eq(portfolio_id)
                & Key("trading_date").eq(trading_date),
            )

            items = response.get("Items", [])
            self._log("info", f"Benchmark query returned {len(items)} items")

            if items:
                self._log(
                    "info",
                    f"Found benchmark data: {items[0].get('synthetic_portfolio_id', 'N/A')}",
                )
                return items[0]  # Use first matching benchmark
            self._log(
                "warning",
                f"No benchmark items found for {portfolio_id} on {trading_date}",
            )

        except ClientError as e:
            self._log(
                "error",
                f"ClientError querying benchmark data for {portfolio_id} on {trading_date}: {e}",
            )
        except Exception as e:
            self._log("error", f"Error retrieving benchmark data: {e}")

        return None

    def _calculate_active_weight(
        self, portfolio: Portfolio, benchmark_data: dict[str, Any]
    ) -> float:
        """
        Calculate portfolio active weight as the sum of individual position active weights.

        Active weight for the portfolio is calculated as the sum of absolute active weights
        of all positions in the portfolio for that trading date.

        Args:
            portfolio: Portfolio object with positions
            benchmark_data: Benchmark data dictionary (for reference)

        Returns:
            Portfolio active weight (sum of position active weights)
        """
        try:
            if not hasattr(portfolio, "positions") or not portfolio.positions:
                self._log(
                    "warning",
                    f"No positions found for portfolio {portfolio.portfolio_id}",
                )
                return 0.0

            # Sum up the active weights from all positions (preserving sign)
            total_active_weight = 0.0
            position_count = 0

            for ticker, position in portfolio.positions.items():
                try:
                    # Get the position's active weight (should be calculated at position level)
                    if (
                        hasattr(position, "active_weight")
                        and position.active_weight is not None
                    ):
                        # Sum active weights preserving sign (positive = overweight, negative = underweight)
                        total_active_weight += position.active_weight
                        position_count += 1
                    else:
                        # If position doesn't have active_weight, calculate it
                        # This is a fallback - ideally positions should have this calculated
                        position_weight = (
                            position.portfolio_weight
                            if hasattr(position, "portfolio_weight")
                            else 0.0
                        )
                        benchmark_weight = (
                            position.benchmark_weight
                            if hasattr(position, "benchmark_weight")
                            else 0.0
                        )
                        active_weight = position_weight - benchmark_weight
                        total_active_weight += active_weight
                        position_count += 1

                except Exception as e:
                    self._log(
                        "warning",
                        f"Failed to get active weight for position {ticker}: {e}",
                    )
                    continue

            if position_count == 0:
                self._log(
                    "warning",
                    f"No valid positions with active weights for portfolio {portfolio.portfolio_id}",
                )
                return 0.0

            # The portfolio active weight is the sum of position active weights
            # Positive = net overweight, negative = net underweight vs benchmark
            portfolio_active_weight = total_active_weight

            self._log(
                "debug",
                f"Portfolio {portfolio.portfolio_id} active weight: {portfolio_active_weight:.4f} from {position_count} positions",
            )

            return portfolio_active_weight

        except Exception as e:
            self._log("error", f"Failed to calculate portfolio active weight: {e}")
            return 0.0

    def _calculate_active_cumulative_return(
        self, portfolio: Portfolio, benchmark_data: dict[str, Any]
    ) -> float:
        """
        Calculate active cumulative return vs benchmark.

        Formula: Active Cumulative Return = Portfolio Cumulative Return - Benchmark Cumulative Return

        Args:
            portfolio: Portfolio object with cumulative_return
            benchmark_data: Benchmark data dictionary with cumulative_return

        Returns:
            Active cumulative return value
        """
        try:
            # Get benchmark cumulative return
            benchmark_cumulative_return = float(
                benchmark_data.get("cumulative_return", 0)
            )

            # Calculate active cumulative return (portfolio cumulative return - benchmark cumulative return)
            active_cumulative_return = (
                portfolio.cumulative_return - benchmark_cumulative_return
            )

            self._log(
                "debug",
                f"Active cumulative return: portfolio={portfolio.cumulative_return:.6f}, benchmark={benchmark_cumulative_return:.6f}, active={active_cumulative_return:.6f}",
            )

            return active_cumulative_return

        except Exception as e:
            self._log("warning", f"Failed to calculate active cumulative return: {e}")
            return 0.0

    def _calculate_tracking_error(
        self, portfolio_snapshots: list[Portfolio], benchmark_data: dict[str, Any]
    ) -> float:
        """
        Calculate tracking error using rolling window of returns.

        Tracking error is the standard deviation of active returns (portfolio - benchmark).

        Args:
            portfolio_snapshots: List of Portfolio objects (30-day window)
            benchmark_data: Benchmark data dictionary

        Returns:
            Annualized tracking error
        """
        try:
            if len(portfolio_snapshots) < 30:
                return 0.0

            # Get benchmark returns for the entire date range in one query
            if portfolio_snapshots and portfolio_snapshots[0].synthetic_portfolio_id:
                start_date = portfolio_snapshots[0].trading_date.strftime("%Y-%m-%d")
                end_date = portfolio_snapshots[-1].trading_date.strftime("%Y-%m-%d")
                benchmark_returns = self._get_benchmark_returns_range(
                    portfolio_snapshots[0].synthetic_portfolio_id, start_date, end_date
                )
            else:
                benchmark_returns = {}

            # Calculate active returns for the window
            active_returns = []
            for portfolio in portfolio_snapshots:
                trading_date = portfolio.trading_date.strftime("%Y-%m-%d")
                benchmark_return = benchmark_returns.get(trading_date, 0.0)
                active_return = portfolio.daily_return - benchmark_return
                active_returns.append(active_return)

            # Calculate standard deviation of active returns
            if not active_returns:
                return 0.0

            mean_active_return = sum(active_returns) / len(active_returns)
            variance = sum((r - mean_active_return) ** 2 for r in active_returns) / len(
                active_returns
            )
            daily_tracking_error = variance**0.5

            # Annualize (multiply by sqrt of trading days per year)
            return daily_tracking_error * (252**0.5)

        except Exception as e:
            self._log("warning", f"Failed to calculate tracking error: {e}")
            return 0.0

    def _get_benchmark_returns_range(
        self, synthetic_portfolio_id: str, start_date: str, end_date: str
    ) -> dict[str, float]:
        """
        Get benchmark daily returns for a date range in a single query.

        Args:
            synthetic_portfolio_id: ID of the synthetic portfolio
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format

        Returns:
            Dictionary mapping trading_date -> daily_return
        """
        try:
            if not synthetic_portfolio_id:
                return {}

            # Query synthetic portfolio snapshots table for date range
            synthetic_snapshots_table = self.dynamodb.Table(
                "llm-investing-coach-dev-synthetic-portfolio-snapshots"
            )

            response = synthetic_snapshots_table.query(
                KeyConditionExpression=Key("synthetic_portfolio_id").eq(
                    synthetic_portfolio_id
                )
                & Key("trading_date").between(start_date, end_date)
            )

            benchmark_returns = {}
            items = response.get("Items", [])

            for item in items:
                trading_date = item.get(
                    "trading_date", ""
                )  # Already in YYYY-MM-DD format
                daily_return = float(item.get("daily_return", 0.0))
                benchmark_returns[trading_date] = daily_return

            self._log(
                "debug",
                f"Retrieved {len(benchmark_returns)} benchmark returns for {synthetic_portfolio_id} from {start_date} to {end_date}",
            )

            return benchmark_returns

        except Exception as e:
            self._log(
                "warning",
                f"Failed to get benchmark returns range for {synthetic_portfolio_id} from {start_date} to {end_date}: {e}",
            )
            return {}

    def _persist_portfolio_snapshots(
        self, portfolio_snapshots: list[Portfolio]
    ) -> dict[str, int]:
        """
        Persist portfolio snapshots to DynamoDB using dual-table pattern.

        Stores:
        1. All snapshots in portfolio-snapshots table (historical)
        2. Latest snapshot in portfolios table (current state)

        Args:
            portfolio_snapshots: List of Portfolio objects

        Returns:
            Dictionary with success and error counts
        """
        success_count = 0
        error_count = 0
        latest_snapshot = None
        latest_item_for_main_table = None

        # Find the latest snapshot (most recent trading_date)
        if portfolio_snapshots:
            latest_snapshot = max(portfolio_snapshots, key=lambda p: p.trading_date)
            self._log(
                "info",
                f"Latest snapshot identified: {latest_snapshot.portfolio_id} on {latest_snapshot.trading_date}",
            )

        # First pass: Store all snapshots in historical table and identify latest
        for portfolio in portfolio_snapshots:
            try:
                # Convert to DynamoDB item
                item = portfolio.to_dynamodb_item()

                # Convert float values to Decimal for DynamoDB
                item = self._convert_floats_to_decimals(item)

                # Store in historical snapshots table
                self.portfolio_snapshots_table.put_item(Item=item)

                # If this is the latest snapshot, prepare item for main table
                if (
                    latest_snapshot
                    and portfolio.trading_date == latest_snapshot.trading_date
                ):
                    # Create item for portfolios table (latest snapshot only)
                    latest_item_for_main_table = item.copy()
                    # Remove trading_date from the item since portfolios table uses portfolio_id as primary key
                    latest_item_for_main_table.pop("trading_date", None)
                    self._log(
                        "info",
                        f"Prepared latest snapshot for main table: {portfolio.portfolio_id} on {portfolio.trading_date}",
                    )

                success_count += 1

            except Exception as e:
                self._log(
                    "error",
                    f"Failed to persist portfolio snapshot for {portfolio.trading_date}: {e}",
                )
                error_count += 1

        # Second pass: Update main portfolios table with the latest snapshot
        if latest_item_for_main_table:
            try:
                self.portfolios_table.put_item(Item=latest_item_for_main_table)
                self._log(
                    "info",
                    f"✅ Updated main portfolios table with latest snapshot for {latest_item_for_main_table.get('portfolio_id')}",
                )
                self._log(
                    "info",
                    f"   Latest market value: ${latest_item_for_main_table.get('total_market_value', 0)}",
                )
                self._log(
                    "info",
                    f"   Latest daily return: {latest_item_for_main_table.get('daily_return', 0):.4f}",
                )
            except Exception as e:
                self._log("error", f"Failed to update main portfolios table: {e}")
                error_count += 1

        self._log(
            "info",
            f"Portfolio snapshot persistence: {success_count} success, {error_count} errors",
        )

        return {"success_count": success_count, "error_count": error_count}

    def _convert_floats_to_decimals(self, obj):
        """Convert float values to Decimal for DynamoDB compatibility."""
        if isinstance(obj, dict):
            return {k: self._convert_floats_to_decimals(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._convert_floats_to_decimals(v) for v in obj]
        if isinstance(obj, float):
            return Decimal(str(obj))
        return obj

    def get_latest_portfolio(self, portfolio_id: str) -> Portfolio | None:
        """
        Get the latest portfolio snapshot from the portfolios table.

        Args:
            portfolio_id: Portfolio identifier

        Returns:
            Latest Portfolio object or None if not found
        """
        try:
            response = self.portfolios_table.get_item(
                Key={"portfolio_id": portfolio_id}
            )

            if "Item" in response:
                # Add a dummy trading_date since it's required by Portfolio model
                item = response["Item"]
                if "trading_date" not in item:
                    item["trading_date"] = item.get(
                        "last_updated", datetime.now(UTC).isoformat()
                    )

                portfolio = Portfolio.from_dynamodb_item(item)
                self._log(
                    "debug", f"Retrieved latest portfolio snapshot for {portfolio_id}"
                )
                return portfolio
            self._log("debug", f"No latest portfolio snapshot found for {portfolio_id}")
            return None

        except Exception as e:
            self._log("error", f"Failed to retrieve latest portfolio snapshot: {e}")
            return None

    def get_portfolio_snapshots(
        self,
        portfolio_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int = 0,
    ) -> dict[str, Any]:
        """
        Retrieve portfolio snapshots with optimized pagination and performance.

        Enhanced version with performance optimizations:
        - Unlimited pagination support (limit=0 means no limit)
        - Optimized DynamoDB queries with projection expressions
        - Efficient date range filtering using KeyConditionExpression
        - Decimal to float conversion for JSON serialization

        Args:
            portfolio_id: Portfolio identifier
            start_date: Optional start date filter (YYYY-MM-DD)
            end_date: Optional end date filter (YYYY-MM-DD)
            limit: Maximum number of items to return (0 = no limit)

        Returns:
            Dictionary with portfolio snapshots and metadata
        """
        try:
            self._log("info", f"Retrieving portfolio snapshots for {portfolio_id}")
            if limit > 0:
                self._log("info", f"Limit: {limit}")
            else:
                self._log("info", "No limit - retrieving all snapshots")

            # Build query with performance optimizations
            query_kwargs = {
                "KeyConditionExpression": Key("portfolio_id").eq(portfolio_id),
                "ScanIndexForward": False,  # Most recent first
                # Exclude unnecessary fields at DynamoDB level for better performance
                "ProjectionExpression": "portfolio_id, trading_date, total_market_value, daily_return, cumulative_return, cash_balance, position_weights, number_of_positions",
            }

            # Add date range filtering using KeyConditionExpression (trading_date is sort key)
            if start_date and end_date:
                query_kwargs["KeyConditionExpression"] = Key("portfolio_id").eq(
                    portfolio_id
                ) & Key("trading_date").between(start_date, end_date)
            elif start_date:
                query_kwargs["KeyConditionExpression"] = Key("portfolio_id").eq(
                    portfolio_id
                ) & Key("trading_date").gte(start_date)
            elif end_date:
                query_kwargs["KeyConditionExpression"] = Key("portfolio_id").eq(
                    portfolio_id
                ) & Key("trading_date").lte(end_date)

            # Use shared pagination utility - handles unlimited data retrieval
            snapshots = paginated_query(
                self.portfolio_snapshots_table, query_kwargs, limit
            )

            # Convert Decimal types to float for JSON serialization
            processed_snapshots = []
            for snapshot in snapshots:
                processed_snapshot = self._convert_decimals_to_floats(snapshot)
                processed_snapshots.append(processed_snapshot)

            self._log(
                "info", f"Retrieved {len(processed_snapshots)} portfolio snapshots"
            )

            return {
                "status": "success",
                "portfolio_id": portfolio_id,
                "count": len(processed_snapshots),
                "snapshots": processed_snapshots,
                "date_range": {"start_date": start_date, "end_date": end_date},
                "message": f"Retrieved {len(processed_snapshots)} portfolio snapshots",
            }

        except Exception as e:
            self._log("error", f"Portfolio snapshot retrieval error: {e}")
            msg = f"Portfolio snapshot retrieval failed: {e!s}"
            raise LambdaError(msg)

    def _convert_decimals_to_floats(self, obj: Any) -> Any:
        """
        Convert Decimal objects to float for JSON serialization.

        Migrated from portfolio_pipeline_handler utility function.

        Args:
            obj: Object to convert

        Returns:
            Object with Decimals converted to floats
        """
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, dict):
            return {k: self._convert_decimals_to_floats(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._convert_decimals_to_floats(item) for item in obj]
        return obj
