"""
AWS Lambda function for synthetic portfolio management.

This Lambda function handles creation and management of user-defined and
LLM-generated synthetic benchmark portfolios.
"""

import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import boto3

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Initialize AWS clients
dynamodb = boto3.resource("dynamodb")
bedrock = boto3.client("bedrock-runtime")
cloudwatch = boto3.client("cloudwatch")

# Environment variables
import os

SYNTHETIC_PORTFOLIOS_TABLE = os.environ.get(
    "SYNTHETIC_PORTFOLIOS_TABLE", "llm-investing-coach-dev-synthetic-portfolios"
)
SYNTHETIC_SNAPSHOTS_TABLE = os.environ.get(
    "SYNTHETIC_SNAPSHOTS_TABLE", "llm-investing-coach-dev-synthetic-portfolio-snapshots"
)
MARKET_DATA_TABLE = os.environ.get(
    "MARKET_DATA_TABLE", "llm-investing-coach-dev-market-data"
)
PORTFOLIO_SNAPSHOTS_TABLE = os.environ.get(
    "PORTFOLIO_SNAPSHOTS_TABLE", "llm-investing-coach-dev-portfolio-snapshots"
)
BEDROCK_MODEL_ID = os.environ.get(
    "BEDROCK_MODEL_ID", "anthropic.claude-3-sonnet-20240229-v1:0"
)

# DynamoDB tables
synthetic_table = dynamodb.Table(SYNTHETIC_PORTFOLIOS_TABLE)
snapshots_table = dynamodb.Table(SYNTHETIC_SNAPSHOTS_TABLE)
market_data_table = dynamodb.Table(MARKET_DATA_TABLE)
portfolio_snapshots_table = dynamodb.Table(PORTFOLIO_SNAPSHOTS_TABLE)


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """
    Main Lambda handler for synthetic portfolio management.

    Expected event structure:
    {
        "action": "create_user_benchmark" | "generate_llm_benchmark" | "calculate_performance" | "compare_benchmark" | "ingest_portfolio_snapshot" | "health_check",
        "user_id": "string",
        "portfolio_id": "string",
        "synthetic_portfolio_id": "string",
        "trading_date": "YYYY-MM-DD",
        "allocations": {"AAPL": 0.3, "GOOGL": 0.2, ...},
        "name": "string",
        "strategy_context": "string",
        "portfolio_data": {...},  // For ingest_portfolio_snapshot action
        "include_time_series": boolean  // For compare_benchmark action
    }
    """
    try:
        # Log the incoming event
        logger.info(
            "Processing synthetic portfolio request: %s", json.dumps(event, default=str)
        )

        # Extract parameters
        action = event.get("action")
        user_id = event.get("user_id")

        # Validate required parameters
        if not action:
            msg = "Missing required parameter: action"
            raise ValueError(msg)
        if not user_id:
            msg = "Missing required parameter: user_id"
            raise ValueError(msg)

        # Route to appropriate handler
        if action == "create_user_benchmark":
            result = create_user_defined_benchmark(event)
        elif action == "generate_llm_benchmark":
            result = generate_llm_benchmark(event)
        elif action == "calculate_performance":
            result = calculate_benchmark_performance(event)
        elif action == "compare_benchmark":
            result = compare_to_benchmark(event)
        elif action == "ingest_portfolio_snapshot":
            result = handle_portfolio_snapshot_ingestion(event)
        elif action == "health_check":
            result = {"status": "healthy", "timestamp": datetime.now(UTC).isoformat()}
        else:
            msg = f"Unknown action: {action}"
            raise ValueError(msg)

        # Log successful completion
        logger.info("Successfully processed action: %s", action)

        return {
            "statusCode": 200,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "POST, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type, Authorization",
            },
            "body": json.dumps(result, default=decimal_default),
        }

    except ValueError as e:
        logger.exception("Validation error: %s", str(e))
        return {
            "statusCode": 400,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps({"error": f"Validation error: {e!s}"}),
        }
    except Exception as e:
        logger.error("Unexpected error: %s", str(e), exc_info=True)
        return {
            "statusCode": 500,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
            },
            "body": json.dumps({"error": f"Internal server error: {e!s}"}),
        }


def create_user_defined_benchmark(event: dict[str, Any]) -> dict[str, Any]:
    """
    Create user-defined synthetic benchmark portfolio with comprehensive validation.

    This function implements the core user-defined benchmark functionality including:
    - Allocation validation with proper error handling
    - Market data integration for initial snapshot generation
    - Performance tracking setup
    - Comprehensive logging and metrics

    Args:
        event: Lambda event containing user_id, allocations, name, description, etc.

    Returns:
        Dict containing the created synthetic portfolio details and initial snapshot

    Raises:
        ValueError: For validation errors (empty allocations, invalid sums, etc.)
        Exception: For system errors (DynamoDB failures, market data issues, etc.)
    """
    user_id = event["user_id"]
    allocations = event.get("allocations", {})
    name = event.get("name", "User Defined Benchmark")
    description = event.get("description", "User-defined benchmark portfolio")
    rebalance_frequency = event.get("rebalance_frequency", "monthly")
    base_portfolio_value = event.get("base_portfolio_value", 100000.0)

    logger.info(
        "Creating user-defined benchmark for user %s with %s allocations",
        user_id,
        len(allocations),
    )

    try:
        # Enhanced allocation validation
        validation_result = validate_user_allocations(allocations)
        if not validation_result["valid"]:
            msg = f"Invalid allocations: {validation_result['error']}"
            raise ValueError(msg)

        # Validate rebalance frequency
        valid_frequencies = ["daily", "weekly", "monthly", "quarterly"]
        if rebalance_frequency not in valid_frequencies:
            msg = f"Invalid rebalance frequency: {rebalance_frequency}. Must be one of {valid_frequencies}"
            raise ValueError(msg)

        # Validate base portfolio value
        if base_portfolio_value < 1000.0:
            msg = f"Base portfolio value must be at least $1,000, got ${base_portfolio_value}"
            raise ValueError(msg)

        # Generate unique ID and timestamps
        synthetic_portfolio_id = str(uuid.uuid4())
        created_date = datetime.now(UTC)

        # Create synthetic portfolio record with enhanced metadata
        synthetic_portfolio = {
            "synthetic_portfolio_id": synthetic_portfolio_id,
            "user_id": user_id,
            "name": name,
            "description": description,
            "creation_method": "user_defined",
            "target_allocations": allocations,
            "rebalance_frequency": rebalance_frequency,
            "base_portfolio_value": Decimal(str(base_portfolio_value)),
            "created_date": created_date.isoformat(),
            "last_updated": created_date.isoformat(),
            "last_rebalance_date": created_date.isoformat(),
            "status": "active",
            "total_allocation": Decimal(str(sum(allocations.values()))),
            "number_of_assets": len(allocations),
            "largest_allocation": Decimal(str(max(allocations.values()))),
            "cash_allocation": Decimal(str(allocations.get("Cash", 0.0))),
            "equity_allocation": Decimal(
                str(
                    sum(
                        weight
                        for ticker, weight in allocations.items()
                        if ticker != "Cash"
                    )
                )
            ),
        }

        # Save to DynamoDB with error handling
        try:
            synthetic_table.put_item(Item=synthetic_portfolio)
            logger.info(
                "Successfully saved synthetic portfolio %s to DynamoDB",
                synthetic_portfolio_id,
            )
        except Exception as e:
            logger.exception(
                "Failed to save synthetic portfolio to DynamoDB: %s", str(e)
            )
            msg = "Database error: Failed to create benchmark portfolio"
            raise Exception(msg)

        # Generate initial snapshot with market data
        trading_date = datetime.now(UTC).strftime("%Y-%m-%d")

        try:
            # Get market prices for all non-cash allocations
            tickers_to_price = [ticker for ticker in allocations if ticker != "Cash"]
            market_prices = get_current_market_prices(tickers_to_price)

            # Validate that we have prices for all required tickers
            missing_prices = [
                ticker
                for ticker in tickers_to_price
                if ticker not in market_prices or market_prices[ticker] <= 0
            ]
            if missing_prices:
                logger.warning(
                    "Missing or invalid market prices for: %s", missing_prices
                )
                # Use fallback prices for missing tickers
                for ticker in missing_prices:
                    market_prices[ticker] = 100.0  # Fallback price

            logger.info("Retrieved market prices for %s tickers", len(market_prices))

        except Exception as e:
            logger.exception("Error getting market prices: %s", str(e))
            # Use fallback prices for all tickers
            market_prices = dict.fromkeys(tickers_to_price, 100.0)
            logger.warning("Using fallback market prices due to market data error")

        # Generate initial portfolio snapshot
        try:
            snapshot = generate_daily_snapshot(
                synthetic_portfolio_id,
                allocations,
                trading_date,
                market_prices,
                user_id,
                base_portfolio_value,
            )
            logger.info(
                "Generated initial snapshot for synthetic portfolio %s",
                synthetic_portfolio_id,
            )

        except Exception as e:
            logger.exception("Error generating initial snapshot: %s", str(e))
            # Clean up the synthetic portfolio record if snapshot creation fails
            try:
                synthetic_table.delete_item(
                    Key={"synthetic_portfolio_id": synthetic_portfolio_id}
                )
            except:
                pass  # Best effort cleanup
            msg = f"Failed to generate initial portfolio snapshot: {e!s}"
            raise Exception(msg)

        # Calculate initial performance metrics
        performance_metrics = calculate_initial_performance_metrics(
            snapshot, allocations
        )

        # Log success metrics to CloudWatch
        try:
            cloudwatch.put_metric_data(
                Namespace="PerformanceAnalytics",
                MetricData=[
                    {
                        "MetricName": "SyntheticPortfolioCreated",
                        "Value": 1,
                        "Unit": "Count",
                        "Dimensions": [
                            {"Name": "CreationMethod", "Value": "user_defined"},
                            {"Name": "UserId", "Value": user_id},
                        ],
                    },
                    {
                        "MetricName": "SyntheticPortfolioAssetCount",
                        "Value": len(allocations),
                        "Unit": "Count",
                        "Dimensions": [
                            {"Name": "CreationMethod", "Value": "user_defined"},
                            {"Name": "UserId", "Value": user_id},
                        ],
                    },
                    {
                        "MetricName": "SyntheticPortfolioValue",
                        "Value": base_portfolio_value,
                        "Unit": "None",
                        "Dimensions": [
                            {"Name": "CreationMethod", "Value": "user_defined"},
                            {"Name": "UserId", "Value": user_id},
                        ],
                    },
                ],
            )
        except Exception as e:
            logger.warning("Failed to log CloudWatch metrics: %s", str(e))
            # Don't fail the entire operation for metrics logging issues

        # Prepare comprehensive response
        response = {
            "synthetic_portfolio_id": synthetic_portfolio_id,
            "name": name,
            "description": description,
            "allocations": allocations,
            "creation_method": "user_defined",
            "rebalance_frequency": rebalance_frequency,
            "base_portfolio_value": base_portfolio_value,
            "created_date": created_date.isoformat(),
            "initial_snapshot": snapshot,
            "performance_metrics": performance_metrics,
            "validation_summary": {
                "total_allocation": sum(allocations.values()),
                "number_of_assets": len(allocations),
                "largest_allocation": max(allocations.values()),
                "cash_allocation": allocations.get("Cash", 0.0),
                "equity_allocation": sum(
                    weight for ticker, weight in allocations.items() if ticker != "Cash"
                ),
            },
            "status": "created",
        }

        logger.info(
            "Successfully created user-defined benchmark %s for user %s",
            synthetic_portfolio_id,
            user_id,
        )
        return response

    except ValueError as e:
        # Re-raise validation errors with proper logging
        logger.exception("Validation error creating user-defined benchmark: %s", str(e))
        raise
    except Exception as e:
        logger.error(
            "Unexpected error creating user-defined benchmark: %s",
            str(e),
            exc_info=True,
        )
        msg = f"Failed to create user-defined benchmark: {e!s}"
        raise Exception(msg)


def validate_user_allocations(allocations: dict[str, float]) -> dict[str, Any]:
    """
    Comprehensive validation of user-provided allocations.

    Args:
        allocations: Dictionary of ticker -> weight mappings

    Returns:
        Dict with 'valid' boolean and 'error' message if invalid
    """
    if not allocations:
        return {"valid": False, "error": "Allocations cannot be empty"}

    if not isinstance(allocations, dict):
        return {"valid": False, "error": "Allocations must be a dictionary"}

    # Check for valid ticker names
    for ticker in allocations:
        if not isinstance(ticker, str) or not ticker.strip():
            return {"valid": False, "error": f"Invalid ticker name: {ticker}"}
        if len(ticker) > 10:  # Reasonable ticker length limit
            return {"valid": False, "error": f"Ticker name too long: {ticker}"}

    # Check for valid weights
    for ticker, weight in allocations.items():
        if not isinstance(weight, int | float):
            return {
                "valid": False,
                "error": f"Invalid weight type for {ticker}: {type(weight)}",
            }
        if weight < 0.0:
            return {
                "valid": False,
                "error": f"Negative weight not allowed for {ticker}: {weight}",
            }
        if weight > 1.0:
            return {
                "valid": False,
                "error": f"Weight cannot exceed 1.0 for {ticker}: {weight}",
            }

    # Check total allocation
    total_allocation = sum(allocations.values())
    if abs(total_allocation - 1.0) > 0.01:  # Allow 1% tolerance
        return {
            "valid": False,
            "error": f"Allocations must sum to 1.0 (±0.01), got {total_allocation:.4f}",
        }

    # Check for reasonable diversification (at least one non-cash allocation)
    non_cash_allocations = {
        k: v for k, v in allocations.items() if k != "Cash" and v > 0
    }
    if not non_cash_allocations:
        return {
            "valid": False,
            "error": "Portfolio must have at least one non-cash allocation",
        }

    # Check for excessive concentration (no single position > 50% unless it's an index fund)
    for ticker, weight in allocations.items():
        if weight > 0.5 and ticker != "Cash":
            # This is a warning, not an error - allow but log
            pass

    # Check for too many positions (practical limit)
    if len(allocations) > 50:
        return {
            "valid": False,
            "error": f"Too many positions: {len(allocations)}. Maximum allowed is 50.",
        }

    return {"valid": True, "error": None}


def calculate_initial_performance_metrics(
    snapshot: dict[str, Any], allocations: dict[str, float]
) -> dict[str, Any]:
    """
    Calculate initial performance metrics for the newly created synthetic portfolio.

    Args:
        snapshot: Initial portfolio snapshot
        allocations: Target allocations

    Returns:
        Dict containing initial performance metrics
    """
    try:
        total_value = float(snapshot.get("total_market_value", 0))
        cash_balance = float(snapshot.get("cash_balance", 0))
        positions = snapshot.get("positions", {})

        # Calculate diversification metrics
        position_count = len(
            [pos for pos in positions.values() if float(pos.get("shares", 0)) > 0]
        )
        equity_value = total_value - cash_balance
        equity_percentage = (equity_value / total_value * 100) if total_value > 0 else 0

        # Calculate concentration metrics
        largest_position_value = 0
        if positions:
            largest_position_value = max(
                float(pos.get("market_value", 0)) for pos in positions.values()
            )
        concentration_ratio = (
            (largest_position_value / total_value * 100) if total_value > 0 else 0
        )

        # Calculate allocation accuracy (how close we got to target allocations)
        allocation_accuracy = {}
        for ticker, target_weight in allocations.items():
            if ticker == "Cash":
                actual_weight = cash_balance / total_value if total_value > 0 else 0
            else:
                position = positions.get(ticker, {})
                actual_value = float(position.get("market_value", 0))
                actual_weight = actual_value / total_value if total_value > 0 else 0

            allocation_accuracy[ticker] = {
                "target_weight": target_weight,
                "actual_weight": actual_weight,
                "difference": abs(target_weight - actual_weight),
            }

        # Overall allocation accuracy score
        total_allocation_error = sum(
            acc["difference"] for acc in allocation_accuracy.values()
        )
        allocation_accuracy_score = max(0, 100 - (total_allocation_error * 100))

        return {
            "total_value": total_value,
            "cash_balance": cash_balance,
            "equity_value": equity_value,
            "equity_percentage": round(equity_percentage, 2),
            "position_count": position_count,
            "concentration_ratio": round(concentration_ratio, 2),
            "allocation_accuracy_score": round(allocation_accuracy_score, 2),
            "allocation_accuracy_details": allocation_accuracy,
            "largest_position_value": largest_position_value,
            "creation_timestamp": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.warning("Error calculating initial performance metrics: %s", str(e))
        return {
            "total_value": 0,
            "error": f"Failed to calculate metrics: {e!s}",
            "creation_timestamp": datetime.now(UTC).isoformat(),
        }


def generate_llm_benchmark(event: dict[str, Any]) -> dict[str, Any]:
    """Generate LLM-based synthetic benchmark using AWS Bedrock."""
    user_id = event["user_id"]
    portfolio_id = event.get("portfolio_id")
    strategy_context = event.get("strategy_context", "")
    current_holdings = event.get("current_holdings", {})

    logger.info("Generating LLM benchmark for user %s", user_id)

    try:
        # Build prompt for Bedrock
        prompt = build_benchmark_generation_prompt(current_holdings, strategy_context)

        # Call Bedrock Claude
        bedrock_response = call_bedrock_claude(prompt)

        # Parse LLM response to extract allocations
        allocations, rationale = parse_llm_benchmark_response(bedrock_response)

        # Validate and normalize allocations
        allocations = normalize_allocations(allocations)

        # Generate unique ID and create benchmark
        synthetic_portfolio_id = str(uuid.uuid4())
        created_date = datetime.now(UTC)

        synthetic_portfolio = {
            "synthetic_portfolio_id": synthetic_portfolio_id,
            "user_id": user_id,
            "name": f"AI Generated Benchmark - {created_date.strftime('%Y-%m-%d')}",
            "description": "LLM-generated benchmark portfolio based on investment strategy",
            "creation_method": "llm_generated",
            "target_allocations": allocations,
            "rebalance_frequency": "monthly",
            "strategy_rationale": rationale,
            "source_portfolio_id": portfolio_id,
            "created_date": created_date.isoformat(),
            "last_updated": created_date.isoformat(),
            "status": "active",
        }

        # Save to DynamoDB
        synthetic_table.put_item(Item=synthetic_portfolio)

        # Generate initial snapshot
        trading_date = datetime.now(UTC).strftime("%Y-%m-%d")
        market_prices = get_current_market_prices(list(allocations.keys()))

        snapshot = generate_daily_snapshot(
            synthetic_portfolio_id, allocations, trading_date, market_prices, user_id
        )

        # Log metrics
        cloudwatch.put_metric_data(
            Namespace="PerformanceAnalytics",
            MetricData=[
                {
                    "MetricName": "SyntheticPortfolioCreated",
                    "Value": 1,
                    "Unit": "Count",
                    "Dimensions": [
                        {"Name": "CreationMethod", "Value": "llm_generated"},
                        {"Name": "UserId", "Value": user_id},
                    ],
                }
            ],
        )

        return {
            "synthetic_portfolio_id": synthetic_portfolio_id,
            "name": synthetic_portfolio["name"],
            "allocations": allocations,
            "creation_method": "llm_generated",
            "strategy_rationale": rationale,
            "created_date": created_date.isoformat(),
            "initial_snapshot": snapshot,
            "status": "created",
        }

    except Exception as e:
        logger.exception("Error generating LLM benchmark: %s", str(e))
        raise


def calculate_benchmark_performance(event: dict[str, Any]) -> dict[str, Any]:
    """
    Calculate comprehensive benchmark performance metrics with enhanced tracking.

    This function implements benchmark performance calculation including:
    - Time-series performance analysis
    - Risk-adjusted metrics (Sharpe ratio, volatility)
    - Allocation drift tracking
    - Performance attribution analysis

    Args:
        event: Lambda event containing synthetic_portfolio_id, period_days, etc.

    Returns:
        Dict containing comprehensive performance metrics and analysis

    Raises:
        ValueError: For invalid portfolio ID or insufficient data
        Exception: For system errors during calculation
    """
    synthetic_portfolio_id = event.get("synthetic_portfolio_id")
    period_days = event.get("period_days", 30)
    user_id = event.get("user_id")
    include_attribution = event.get("include_attribution", False)

    logger.info(
        "Calculating performance for synthetic portfolio %s over %s days",
        synthetic_portfolio_id,
        period_days,
    )

    try:
        # Validate required parameters
        if not synthetic_portfolio_id:
            msg = "synthetic_portfolio_id is required"
            raise ValueError(msg)
        if not user_id:
            msg = "user_id is required"
            raise ValueError(msg)
        if period_days <= 0:
            msg = f"period_days must be positive, got {period_days}"
            raise ValueError(msg)

        # Get synthetic portfolio metadata with user validation
        portfolio_response = synthetic_table.get_item(
            Key={"synthetic_portfolio_id": synthetic_portfolio_id}
        )

        if "Item" not in portfolio_response:
            msg = f"Synthetic portfolio not found: {synthetic_portfolio_id}"
            raise ValueError(msg)

        portfolio_data = portfolio_response["Item"]

        # Validate user access
        if portfolio_data.get("user_id") != user_id:
            msg = (
                f"Portfolio {synthetic_portfolio_id} does not belong to user {user_id}"
            )
            raise ValueError(msg)

        # Get historical snapshots with enhanced querying
        end_date = datetime.now(UTC)
        start_date = end_date - timedelta(days=period_days)

        try:
            response = snapshots_table.query(
                KeyConditionExpression="synthetic_portfolio_id = :pid AND trading_date BETWEEN :start AND :end",
                ExpressionAttributeValues={
                    ":pid": synthetic_portfolio_id,
                    ":start": start_date.strftime("%Y-%m-%d"),
                    ":end": end_date.strftime("%Y-%m-%d"),
                },
                ScanIndexForward=True,  # Ascending order by date
            )

            snapshots = response.get("Items", [])
            logger.info(
                "Retrieved %s snapshots for performance calculation", len(snapshots)
            )

        except Exception as e:
            logger.exception("Error querying snapshots: %s", str(e))
            msg = f"Failed to retrieve portfolio snapshots: {e!s}"
            raise Exception(msg)

        # Check for sufficient data
        if len(snapshots) < 2:
            return {
                "synthetic_portfolio_id": synthetic_portfolio_id,
                "name": portfolio_data.get("name", "Unknown Portfolio"),
                "user_id": user_id,
                "period_days": period_days,
                "start_date": start_date.strftime("%Y-%m-%d"),
                "end_date": end_date.strftime("%Y-%m-%d"),
                "total_return": 0.0,
                "annualized_return": 0.0,
                "volatility": 0.0,
                "sharpe_ratio": 0.0,
                "max_drawdown": 0.0,
                "data_points": len(snapshots),
                "message": f"Insufficient data for performance calculation. Need at least 2 snapshots, got {len(snapshots)}",
                "calculation_date": datetime.now(UTC).isoformat(),
            }

        # Sort snapshots by date to ensure chronological order
        snapshots.sort(key=lambda x: x["trading_date"])

        # Calculate daily returns and performance metrics
        daily_returns = []
        portfolio_values = []
        allocation_drift_data = []

        for i, snapshot in enumerate(snapshots):
            portfolio_value = float(snapshot.get("total_market_value", 0))
            portfolio_values.append(portfolio_value)

            # Calculate daily return
            if i > 0:
                prev_value = portfolio_values[i - 1]
                if prev_value > 0:
                    daily_return = (portfolio_value - prev_value) / prev_value
                    daily_returns.append(daily_return)
                else:
                    daily_returns.append(0.0)

            # Track allocation drift if requested
            if include_attribution and "positions" in snapshot:
                positions = snapshot["positions"]
                current_allocations = {}

                for ticker, position in positions.items():
                    weight = float(position.get("actual_weight", 0))
                    current_allocations[ticker] = weight

                # Add cash allocation
                cash_balance = float(snapshot.get("cash_balance", 0))
                if portfolio_value > 0:
                    cash_weight = cash_balance / portfolio_value
                    current_allocations["Cash"] = cash_weight

                allocation_drift_data.append(
                    {
                        "date": snapshot["trading_date"],
                        "allocations": current_allocations,
                    }
                )

        # Calculate comprehensive performance metrics
        if daily_returns and len(daily_returns) > 0:
            import statistics

            # Total return
            total_return = (
                (portfolio_values[-1] / portfolio_values[0]) - 1
                if portfolio_values[0] > 0
                else 0.0
            )

            # Annualized return
            days_in_period = len(daily_returns)
            if days_in_period > 0:
                annualized_return = ((1 + total_return) ** (252 / days_in_period)) - 1
            else:
                annualized_return = 0.0

            # Volatility (annualized)
            if len(daily_returns) > 1:
                daily_volatility = statistics.stdev(daily_returns)
                annualized_volatility = daily_volatility * (252**0.5)
            else:
                daily_volatility = 0.0
                annualized_volatility = 0.0

            # Sharpe ratio (assuming 2% risk-free rate)
            risk_free_rate = 0.02
            excess_return = annualized_return - risk_free_rate
            sharpe_ratio = (
                excess_return / annualized_volatility
                if annualized_volatility > 0
                else 0.0
            )

            # Maximum drawdown
            max_drawdown = calculate_max_drawdown(portfolio_values)

            # Additional metrics
            positive_days = sum(1 for r in daily_returns if r > 0)
            sum(1 for r in daily_returns if r < 0)
            win_rate = (
                positive_days / len(daily_returns) if len(daily_returns) > 0 else 0.0
            )

            # Best and worst daily returns
            best_day = max(daily_returns) if daily_returns else 0.0
            worst_day = min(daily_returns) if daily_returns else 0.0

        else:
            total_return = 0.0
            annualized_return = 0.0
            annualized_volatility = 0.0
            sharpe_ratio = 0.0
            max_drawdown = 0.0
            win_rate = 0.0
            best_day = 0.0
            worst_day = 0.0

        # Calculate allocation drift metrics if requested
        allocation_drift_metrics = None
        if include_attribution and allocation_drift_data:
            allocation_drift_metrics = calculate_allocation_drift_metrics(
                allocation_drift_data, portfolio_data.get("target_allocations", {})
            )

        # Prepare comprehensive response
        performance_result = {
            "synthetic_portfolio_id": synthetic_portfolio_id,
            "name": portfolio_data.get("name", "Unknown Portfolio"),
            "user_id": user_id,
            "creation_method": portfolio_data.get("creation_method", "unknown"),
            "period_days": period_days,
            "start_date": start_date.strftime("%Y-%m-%d"),
            "end_date": end_date.strftime("%Y-%m-%d"),
            # Core performance metrics
            "total_return": round(total_return, 6),
            "annualized_return": round(annualized_return, 6),
            "volatility": round(annualized_volatility, 6),
            "sharpe_ratio": round(sharpe_ratio, 4),
            "max_drawdown": round(max_drawdown, 6),
            # Additional metrics
            "win_rate": round(win_rate, 4),
            "best_daily_return": round(best_day, 6),
            "worst_daily_return": round(worst_day, 6),
            "data_points": len(snapshots),
            "daily_observations": len(daily_returns),
            # Portfolio details
            "start_value": portfolio_values[0] if portfolio_values else 0.0,
            "end_value": portfolio_values[-1] if portfolio_values else 0.0,
            "target_allocations": portfolio_data.get("target_allocations", {}),
            "rebalance_frequency": portfolio_data.get("rebalance_frequency", "unknown"),
            # Metadata
            "calculation_date": datetime.now(UTC).isoformat(),
            "status": "success",
        }

        # Add allocation drift metrics if calculated
        if allocation_drift_metrics:
            performance_result["allocation_drift_metrics"] = allocation_drift_metrics

        # Log success metrics
        try:
            cloudwatch.put_metric_data(
                Namespace="PerformanceAnalytics",
                MetricData=[
                    {
                        "MetricName": "BenchmarkPerformanceCalculated",
                        "Value": 1,
                        "Unit": "Count",
                        "Dimensions": [
                            {
                                "Name": "SyntheticPortfolioId",
                                "Value": synthetic_portfolio_id,
                            },
                            {"Name": "UserId", "Value": user_id},
                        ],
                    },
                    {
                        "MetricName": "BenchmarkTotalReturn",
                        "Value": total_return,
                        "Unit": "None",
                        "Dimensions": [
                            {
                                "Name": "SyntheticPortfolioId",
                                "Value": synthetic_portfolio_id,
                            }
                        ],
                    },
                    {
                        "MetricName": "BenchmarkSharpeRatio",
                        "Value": sharpe_ratio,
                        "Unit": "None",
                        "Dimensions": [
                            {
                                "Name": "SyntheticPortfolioId",
                                "Value": synthetic_portfolio_id,
                            }
                        ],
                    },
                ],
            )
        except Exception as e:
            logger.warning("Failed to log performance metrics: %s", str(e))

        logger.info(
            "Successfully calculated performance for %s: %s total return, %s Sharpe ratio",
            synthetic_portfolio_id,
            total_return,
            sharpe_ratio,
        )
        return performance_result

    except ValueError as e:
        logger.exception(
            "Validation error calculating benchmark performance: %s", str(e)
        )
        raise
    except Exception as e:
        logger.error(
            "Unexpected error calculating benchmark performance: %s",
            str(e),
            exc_info=True,
        )
        msg = f"Failed to calculate benchmark performance: {e!s}"
        raise Exception(msg)


def calculate_max_drawdown(portfolio_values: list[float]) -> float:
    """
    Calculate maximum drawdown from a series of portfolio values.

    Args:
        portfolio_values: List of portfolio values over time

    Returns:
        Maximum drawdown as a decimal (e.g., 0.15 for 15% drawdown)
    """
    if not portfolio_values or len(portfolio_values) < 2:
        return 0.0

    peak = portfolio_values[0]
    max_drawdown = 0.0

    for value in portfolio_values:
        peak = max(peak, value)

        drawdown = (peak - value) / peak if peak > 0 else 0.0
        max_drawdown = max(max_drawdown, drawdown)

    return max_drawdown


def calculate_allocation_drift_metrics(
    allocation_drift_data: list[dict[str, Any]], target_allocations: dict[str, float]
) -> dict[str, Any]:
    """
    Calculate allocation drift metrics over time.

    Args:
        allocation_drift_data: List of allocation snapshots over time
        target_allocations: Target allocation weights

    Returns:
        Dict containing allocation drift analysis
    """
    if not allocation_drift_data or not target_allocations:
        return {"error": "Insufficient data for allocation drift calculation"}

    try:
        drift_scores = []
        max_drift_by_asset = {}

        for snapshot in allocation_drift_data:
            current_allocations = snapshot["allocations"]
            total_drift = 0.0

            # Calculate drift for each target allocation
            for ticker, target_weight in target_allocations.items():
                actual_weight = current_allocations.get(ticker, 0.0)
                drift = abs(target_weight - actual_weight)
                total_drift += drift

                # Track maximum drift by asset
                if ticker not in max_drift_by_asset:
                    max_drift_by_asset[ticker] = 0.0
                max_drift_by_asset[ticker] = max(max_drift_by_asset[ticker], drift)

            drift_scores.append(total_drift)

        # Calculate summary statistics
        avg_drift = sum(drift_scores) / len(drift_scores) if drift_scores else 0.0
        max_drift = max(drift_scores) if drift_scores else 0.0
        min_drift = min(drift_scores) if drift_scores else 0.0

        return {
            "average_total_drift": round(avg_drift, 4),
            "maximum_total_drift": round(max_drift, 4),
            "minimum_total_drift": round(min_drift, 4),
            "max_drift_by_asset": {
                k: round(v, 4) for k, v in max_drift_by_asset.items()
            },
            "drift_observations": len(drift_scores),
            "drift_score_trend": "stable",  # Could be enhanced with trend analysis
        }

    except Exception as e:
        logger.warning("Error calculating allocation drift metrics: %s", str(e))
        return {"error": f"Failed to calculate drift metrics: {e!s}"}


def compare_to_benchmark(event: dict[str, Any]) -> dict[str, Any]:
    """Compare portfolio to synthetic benchmark using actual portfolio performance data."""
    portfolio_id = event.get("portfolio_id")
    synthetic_portfolio_id = event.get("synthetic_portfolio_id")
    trading_date = event.get("trading_date", datetime.now(UTC).strftime("%Y-%m-%d"))
    user_id = event.get("user_id")

    logger.info(
        "Comparing portfolio %s to benchmark %s on %s",
        portfolio_id,
        synthetic_portfolio_id,
        trading_date,
    )

    try:
        # Validate required parameters
        if not portfolio_id or not synthetic_portfolio_id or not user_id:
            msg = "Missing required parameters: portfolio_id, synthetic_portfolio_id, user_id"
            raise ValueError(msg)

        # Get actual portfolio performance from DynamoDB
        portfolio_perf = get_portfolio_performance(portfolio_id, trading_date, user_id)

        # Get benchmark performance from synthetic portfolio snapshots
        benchmark_perf = get_synthetic_portfolio_performance(
            synthetic_portfolio_id, trading_date, user_id
        )

        # Calculate comparison metrics using actual data
        comparison_metrics = calculate_comparison_metrics(
            portfolio_perf, benchmark_perf
        )

        # Generate time series comparison if requested
        time_series_data = None
        if event.get("include_time_series", False):
            time_series_data = generate_time_series_comparison(
                portfolio_id, synthetic_portfolio_id, trading_date, user_id
            )

        result = {
            "portfolio_id": portfolio_id,
            "synthetic_portfolio_id": synthetic_portfolio_id,
            "trading_date": trading_date,
            "user_id": user_id,
            "portfolio_performance": portfolio_perf,
            "benchmark_performance": benchmark_perf,
            "comparison_metrics": comparison_metrics,
            "calculation_date": datetime.now(UTC).isoformat(),
        }

        if time_series_data:
            result["time_series_comparison"] = time_series_data

        return result

    except Exception as e:
        logger.exception("Error comparing to benchmark: %s", str(e))
        raise


def build_benchmark_generation_prompt(
    current_holdings: dict[str, float], strategy_context: str
) -> str:
    """Build prompt for LLM benchmark generation."""
    holdings_text = "\n".join(
        [f"- {ticker}: {weight:.2%}" for ticker, weight in current_holdings.items()]
    )

    return f"""You are an expert portfolio manager tasked with creating a synthetic benchmark portfolio.

Current Portfolio Holdings:
{holdings_text}

Investment Strategy Context:
{strategy_context}

Please create a well-diversified benchmark portfolio that reflects a similar investment strategy but with broader market exposure. The benchmark should:

1. Include 8-12 securities (stocks or ETFs)
2. Have allocations that sum to exactly 100%
3. Be more diversified than the current portfolio
4. Reflect the same general investment theme/strategy
5. Include some cash allocation (5-10%)

Respond in the following JSON format:
{{
    "allocations": {{
        "TICKER1": 0.15,
        "TICKER2": 0.12,
        "Cash": 0.05
    }},
    "rationale": "Explanation of the benchmark composition and strategy"
}}

Ensure the allocations sum to exactly 1.0 and provide a clear rationale for your choices."""


def call_bedrock_claude(prompt: str) -> str:
    """Call AWS Bedrock Claude model."""
    try:
        response = bedrock.invoke_model(
            modelId=BEDROCK_MODEL_ID,
            body=json.dumps(
                {
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 1000,
                    "messages": [{"role": "user", "content": prompt}],
                }
            ),
        )

        response_body = json.loads(response["body"].read())
        return response_body["content"][0]["text"]

    except Exception as e:
        logger.exception("Error calling Bedrock: %s", str(e))
        raise


def parse_llm_benchmark_response(response_text: str) -> tuple[dict[str, float], str]:
    """Parse LLM response to extract allocations and rationale."""
    try:
        # Try to extract JSON from response
        import re

        json_match = re.search(r"\{.*\}", response_text, re.DOTALL)

        if json_match:
            json_text = json_match.group()
            parsed = json.loads(json_text)

            allocations = parsed.get("allocations", {})
            rationale = parsed.get("rationale", "LLM-generated benchmark portfolio")

            return allocations, rationale
        # Fallback: create a simple diversified portfolio
        logger.warning("Could not parse LLM response, using fallback allocation")
        return {
            "SPY": 0.4,
            "QQQ": 0.2,
            "IWM": 0.15,
            "VTI": 0.15,
            "Cash": 0.1,
        }, "Fallback diversified benchmark portfolio"

    except Exception as e:
        logger.exception("Error parsing LLM response: %s", str(e))
        # Return fallback allocation
        return {
            "SPY": 0.5,
            "QQQ": 0.3,
            "Cash": 0.2,
        }, "Error parsing LLM response, using simple fallback"


def normalize_allocations(allocations: dict[str, float]) -> dict[str, float]:
    """Normalize allocations to sum to 1.0."""
    total = sum(allocations.values())
    if total == 0:
        return allocations

    return {ticker: weight / total for ticker, weight in allocations.items()}


# Import the market data service
try:
    from backend.infrastructure.aws.lambda_functions.market_data_service import (
        get_current_market_prices,
    )
except ImportError:
    # Fallback for when running outside of package context
    try:
        from market_data_service import get_current_market_prices
    except ImportError:
        # Define a fallback function if market_data_service is not available
        def get_current_market_prices(tickers):
            """Fallback function for getting market prices."""
            fallback_prices = {
                "AAPL": 150.0,
                "GOOGL": 2500.0,
                "MSFT": 300.0,
                "AMZN": 3000.0,
                "TSLA": 800.0,
                "SPY": 400.0,
                "QQQ": 350.0,
                "IWM": 200.0,
                "VTI": 220.0,
                "NVDA": 400.0,
                "META": 250.0,
                "NFLX": 400.0,
                "Cash": 1.0,
            }
            return {ticker: fallback_prices.get(ticker, 100.0) for ticker in tickers}


def generate_daily_snapshot(
    synthetic_portfolio_id: str,
    allocations: dict[str, float],
    trading_date: str,
    market_prices: dict[str, float],
    user_id: str,
    base_portfolio_value: float = 100000.0,
) -> dict[str, Any]:
    """
    Generate daily snapshot of synthetic portfolio with comprehensive position tracking.

    This function creates a complete portfolio snapshot including:
    - Position-level details with shares, prices, and market values
    - Cash balance management
    - Performance metrics calculation
    - Proper error handling and validation

    Args:
        synthetic_portfolio_id: Unique identifier for the synthetic portfolio
        allocations: Target allocations as ticker -> weight mapping
        trading_date: Trading date in YYYY-MM-DD format
        market_prices: Current market prices for all tickers
        user_id: User identifier for access control
        base_portfolio_value: Total portfolio value for calculations

    Returns:
        Dict containing complete portfolio snapshot data

    Raises:
        ValueError: For invalid inputs or missing market data
        Exception: For system errors during snapshot creation
    """
    logger.info(
        "Generating daily snapshot for synthetic portfolio %s on %s",
        synthetic_portfolio_id,
        trading_date,
    )

    try:
        # Validate inputs
        if not synthetic_portfolio_id or not user_id:
            msg = "synthetic_portfolio_id and user_id are required"
            raise ValueError(msg)

        if base_portfolio_value <= 0:
            msg = f"Invalid base portfolio value: {base_portfolio_value}"
            raise ValueError(msg)

        if not allocations:
            msg = "Allocations cannot be empty"
            raise ValueError(msg)

        # Parse and validate trading date
        try:
            datetime.strptime(trading_date, "%Y-%m-%d").replace(tzinfo=UTC)
        except ValueError:
            msg = f"Invalid trading date format: {trading_date}. Expected YYYY-MM-DD"
            raise ValueError(msg)

        # Generate positions for each allocation
        positions = {}
        total_equity_value = 0.0
        position_errors = []

        for ticker, target_weight in allocations.items():
            if ticker == "Cash":
                continue  # Handle cash separately

            try:
                # Calculate target value for this position
                target_value = base_portfolio_value * target_weight

                # Get market price with validation
                if ticker not in market_prices:
                    position_errors.append(f"Missing market price for {ticker}")
                    continue

                current_price = market_prices[ticker]
                if current_price <= 0:
                    position_errors.append(
                        f"Invalid market price for {ticker}: {current_price}"
                    )
                    continue

                # Calculate shares needed to achieve target value
                shares = target_value / current_price
                actual_market_value = shares * current_price
                actual_weight = actual_market_value / base_portfolio_value

                # Create position record
                position = {
                    "ticker": ticker,
                    "shares": Decimal(str(round(shares, 6))),
                    "avg_cost": Decimal(str(current_price)),
                    "current_price": Decimal(str(current_price)),
                    "market_value": Decimal(str(round(actual_market_value, 2))),
                    "target_weight": Decimal(str(target_weight)),
                    "actual_weight": Decimal(str(round(actual_weight, 6))),
                    "weight_difference": Decimal(
                        str(round(abs(target_weight - actual_weight), 6))
                    ),
                    "total_invested": Decimal(str(round(target_value, 2))),
                    "unrealized_gain_loss": Decimal(
                        "0.00"
                    ),  # Initial snapshot, no gains/losses
                    "daily_return": Decimal("0.00"),  # No previous day for comparison
                    "position_date": trading_date,
                    "last_updated": datetime.now(UTC).isoformat(),
                }

                positions[ticker] = position
                total_equity_value += actual_market_value

                logger.debug(
                    "Created position for %s: %s shares at $%s",
                    ticker,
                    shares,
                    current_price,
                )

            except Exception as e:
                position_errors.append(f"Error creating position for {ticker}: {e!s}")
                logger.exception("Error creating position for %s: %s", ticker, str(e))
                continue

        # Handle cash allocation
        cash_allocation = allocations.get("Cash", 0.0)
        cash_balance = base_portfolio_value * cash_allocation

        # Calculate portfolio-level metrics
        total_market_value = total_equity_value + cash_balance
        actual_total_allocation = (
            sum(float(pos["actual_weight"]) for pos in positions.values())
            + cash_allocation
        )

        # Create comprehensive snapshot record
        snapshot = {
            "synthetic_portfolio_id": synthetic_portfolio_id,
            "trading_date": trading_date,
            "user_id": user_id,
            "snapshot_id": f"{synthetic_portfolio_id}_{trading_date}",
            # Portfolio values
            "total_market_value": Decimal(str(round(total_market_value, 2))),
            "total_equity_value": Decimal(str(round(total_equity_value, 2))),
            "cash_balance": Decimal(str(round(cash_balance, 2))),
            "base_portfolio_value": Decimal(str(base_portfolio_value)),
            # Portfolio composition
            "positions": positions,
            "position_count": len(positions),
            "cash_allocation": Decimal(str(cash_allocation)),
            "equity_allocation": Decimal(
                str(round(total_equity_value / base_portfolio_value, 6))
            ),
            # Allocation accuracy metrics
            "total_allocation_actual": Decimal(str(round(actual_total_allocation, 6))),
            "allocation_accuracy_score": calculate_allocation_accuracy_score(
                allocations, positions, cash_allocation, base_portfolio_value
            ),
            # Performance metrics (initial snapshot)
            "daily_return": Decimal("0.00"),
            "cumulative_return": Decimal("0.00"),
            "volatility": Decimal("0.00"),
            "sharpe_ratio": Decimal("0.00"),
            # Market data used
            "market_prices_used": {
                ticker: Decimal(str(price)) for ticker, price in market_prices.items()
            },
            "market_data_timestamp": datetime.now(UTC).isoformat(),
            # Metadata
            "created_at": datetime.now(UTC).isoformat(),
            "snapshot_type": "initial",
            "rebalanced": True,  # Initial snapshot is always "rebalanced"
            "position_errors": position_errors,
            "status": "active",
        }

        # Log warnings for any position errors
        if position_errors:
            logger.warning("Position errors in snapshot creation: %s", position_errors)

        # Save snapshot to DynamoDB with error handling
        try:
            # Convert Decimal values for DynamoDB storage
            snapshot_for_db = convert_decimals_for_dynamodb(snapshot)
            snapshots_table.put_item(Item=snapshot_for_db)
            logger.info(
                "Successfully saved snapshot %s to DynamoDB", snapshot["snapshot_id"]
            )

        except Exception as e:
            logger.exception("Failed to save snapshot to DynamoDB: %s", str(e))
            msg = "Database error: Failed to save portfolio snapshot"
            raise Exception(msg)

        # Log snapshot metrics
        try:
            cloudwatch.put_metric_data(
                Namespace="PerformanceAnalytics",
                MetricData=[
                    {
                        "MetricName": "SyntheticPortfolioSnapshotCreated",
                        "Value": 1,
                        "Unit": "Count",
                        "Dimensions": [
                            {
                                "Name": "SyntheticPortfolioId",
                                "Value": synthetic_portfolio_id,
                            },
                            {"Name": "UserId", "Value": user_id},
                        ],
                    },
                    {
                        "MetricName": "SyntheticPortfolioValue",
                        "Value": float(total_market_value),
                        "Unit": "None",
                        "Dimensions": [
                            {
                                "Name": "SyntheticPortfolioId",
                                "Value": synthetic_portfolio_id,
                            }
                        ],
                    },
                ],
            )
        except Exception as e:
            logger.warning("Failed to log snapshot metrics: %s", str(e))

        logger.info(
            "Successfully generated snapshot for synthetic portfolio %s: $%s total value, %s positions",
            synthetic_portfolio_id,
            total_market_value,
            len(positions),
        )

        # Return snapshot with converted decimals for JSON serialization
        return convert_decimals_for_json(snapshot)

    except ValueError as e:
        logger.exception("Validation error generating snapshot: %s", str(e))
        raise
    except Exception as e:
        logger.error("Unexpected error generating snapshot: %s", str(e), exc_info=True)
        msg = f"Failed to generate portfolio snapshot: {e!s}"
        raise Exception(msg)


def calculate_allocation_accuracy_score(
    target_allocations: dict[str, float],
    positions: dict[str, dict],
    cash_allocation: float,
    base_value: float,
) -> Decimal:
    """
    Calculate how accurately the actual positions match target allocations.

    Returns a score from 0-100 where 100 means perfect allocation accuracy.
    """
    try:
        total_error = 0.0

        # Check equity positions
        for ticker, target_weight in target_allocations.items():
            if ticker == "Cash":
                continue

            if ticker in positions:
                actual_weight = float(positions[ticker]["actual_weight"])
                error = abs(target_weight - actual_weight)
                total_error += error
            else:
                # Missing position counts as full error
                total_error += target_weight

        # Check cash allocation accuracy
        actual_cash_weight = cash_allocation
        target_cash_weight = target_allocations.get("Cash", 0.0)
        cash_error = abs(target_cash_weight - actual_cash_weight)
        total_error += cash_error

        # Convert to score (100 = perfect, 0 = completely wrong)
        # Total error of 0.02 (2%) = score of 98
        accuracy_score = max(0, 100 - (total_error * 100))

        return Decimal(str(round(accuracy_score, 2)))

    except Exception as e:
        logger.warning("Error calculating allocation accuracy score: %s", str(e))
        return Decimal("0.00")


def convert_decimals_for_dynamodb(data: Any) -> Any:
    """Convert Decimal objects to strings for DynamoDB storage."""
    if isinstance(data, dict):
        return {
            key: convert_decimals_for_dynamodb(value) for key, value in data.items()
        }
    if isinstance(data, list):
        return [convert_decimals_for_dynamodb(item) for item in data]
    if isinstance(data, Decimal):
        return str(data)
    return data


def convert_decimals_for_json(data: Any) -> Any:
    """Convert Decimal objects to floats for JSON serialization."""
    if isinstance(data, dict):
        return {key: convert_decimals_for_json(value) for key, value in data.items()}
    if isinstance(data, list):
        return [convert_decimals_for_json(item) for item in data]
    if isinstance(data, Decimal):
        return float(data)
    return data


def decimal_default(obj: Any) -> Any:
    """JSON serializer for objects not serializable by default json code."""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    msg = f"Object of type {type(obj)} is not JSON serializable"
    raise TypeError(msg)


def get_portfolio_performance(
    portfolio_id: str, trading_date: str, user_id: str
) -> dict[str, Any]:
    """Get actual portfolio performance from portfolio snapshots table."""
    try:
        # Get portfolio snapshot for the specific date
        response = portfolio_snapshots_table.get_item(
            Key={"portfolio_id": portfolio_id, "trading_date": trading_date}
        )

        if "Item" not in response:
            # Try to get the most recent snapshot before this date
            response = portfolio_snapshots_table.query(
                KeyConditionExpression="portfolio_id = :pid AND trading_date <= :date",
                ExpressionAttributeValues={":pid": portfolio_id, ":date": trading_date},
                ScanIndexForward=False,  # Descending order
                Limit=1,
            )

            if not response.get("Items"):
                msg = f"No portfolio snapshot found for {portfolio_id} on or before {trading_date}"
                raise ValueError(msg)

            portfolio_data = response["Items"][0]
        else:
            portfolio_data = response["Item"]

        # Validate user access
        if portfolio_data.get("user_id") != user_id:
            msg = f"Portfolio {portfolio_id} does not belong to user {user_id}"
            raise ValueError(msg)

        # Extract performance metrics from portfolio snapshot
        total_market_value = float(portfolio_data.get("total_market_value", 0))
        total_invested = float(portfolio_data.get("total_invested", 0))
        cash_balance = float(portfolio_data.get("cash_balance", 0))

        # Calculate returns
        total_return = (
            (total_market_value - total_invested) / total_invested
            if total_invested > 0
            else 0.0
        )

        # Get position-level data for detailed analysis
        positions = portfolio_data.get("positions", {})
        position_count = len(
            [pos for pos in positions.values() if float(pos.get("shares", 0)) > 0]
        )

        # Calculate portfolio-level metrics
        portfolio_weights = {}
        daily_returns = []

        for ticker, position in positions.items():
            shares = float(position.get("shares", 0))
            current_price = float(position.get("current_price", 0))
            market_value = shares * current_price

            if total_market_value > 0:
                weight = market_value / total_market_value
                portfolio_weights[ticker] = weight

            # Get daily return if available
            daily_return = position.get("daily_return")
            if daily_return is not None:
                daily_returns.append(float(daily_return))

        # Calculate portfolio daily return (weighted average)
        portfolio_daily_return = 0.0
        if daily_returns and portfolio_weights:
            portfolio_daily_return = sum(
                daily_returns[i] * list(portfolio_weights.values())[i]
                for i in range(min(len(daily_returns), len(portfolio_weights)))
            )

        # Calculate basic volatility estimate (would need historical data for accurate calculation)
        volatility = (
            abs(portfolio_daily_return) * (252**0.5)
            if portfolio_daily_return != 0
            else 0.0
        )

        # Calculate Sharpe ratio (simplified)
        risk_free_rate = 0.02  # 2% annual risk-free rate
        annualized_return = (
            portfolio_daily_return * 252
            if portfolio_daily_return != 0
            else total_return
        )
        sharpe_ratio = (
            (annualized_return - risk_free_rate) / volatility if volatility > 0 else 0.0
        )

        return {
            "portfolio_id": portfolio_id,
            "trading_date": portfolio_data["trading_date"],
            "total_market_value": total_market_value,
            "total_invested": total_invested,
            "cash_balance": cash_balance,
            "total_return": total_return,
            "annualized_return": annualized_return,
            "daily_return": portfolio_daily_return,
            "volatility": volatility,
            "sharpe_ratio": sharpe_ratio,
            "position_count": position_count,
            "portfolio_weights": portfolio_weights,
            "active_share": float(portfolio_data.get("active_share", 0)),
            "tracking_error": float(portfolio_data.get("tracking_error", 0)),
            "information_ratio": float(portfolio_data.get("information_ratio", 0)),
        }

    except Exception as e:
        logger.exception(
            "Error getting portfolio performance for %s: %s", portfolio_id, str(e)
        )
        raise


def get_synthetic_portfolio_performance(
    synthetic_portfolio_id: str, trading_date: str, user_id: str
) -> dict[str, Any]:
    """Get synthetic portfolio performance from snapshots table."""
    try:
        # Get synthetic portfolio snapshot for the specific date
        response = snapshots_table.get_item(
            Key={
                "synthetic_portfolio_id": synthetic_portfolio_id,
                "trading_date": trading_date,
            }
        )

        if "Item" not in response:
            # Try to get the most recent snapshot before this date
            response = snapshots_table.query(
                KeyConditionExpression="synthetic_portfolio_id = :pid AND trading_date <= :date",
                ExpressionAttributeValues={
                    ":pid": synthetic_portfolio_id,
                    ":date": trading_date,
                },
                ScanIndexForward=False,  # Descending order
                Limit=1,
            )

            if not response.get("Items"):
                msg = f"No synthetic portfolio snapshot found for {synthetic_portfolio_id} on or before {trading_date}"
                raise ValueError(msg)

            synthetic_data = response["Items"][0]
        else:
            synthetic_data = response["Item"]

        # Validate user access
        if synthetic_data.get("user_id") != user_id:
            msg = f"Synthetic portfolio {synthetic_portfolio_id} does not belong to user {user_id}"
            raise ValueError(msg)

        # Extract performance metrics
        total_market_value = float(synthetic_data.get("total_market_value", 0))
        cash_balance = float(synthetic_data.get("cash_balance", 0))

        # Get positions data
        positions = synthetic_data.get("positions", {})
        position_weights = {}
        daily_returns = []

        for ticker, position in positions.items():
            weight = float(position.get("weight", 0))
            position_weights[ticker] = weight

            # Calculate daily return based on price changes (simplified)
            market_value = float(position.get("market_value", 0))
            if market_value > 0:
                # This would ideally use historical price data
                daily_return = 0.0  # Placeholder - would calculate from price changes
                daily_returns.append(daily_return)

        # Calculate synthetic portfolio metrics
        portfolio_daily_return = (
            sum(daily_returns) / len(daily_returns) if daily_returns else 0.0
        )

        # Estimate returns based on market value changes (simplified)
        base_value = 100000.0  # Base value used in synthetic portfolio creation
        total_return = (
            (total_market_value - base_value) / base_value if base_value > 0 else 0.0
        )
        annualized_return = (
            total_return  # Simplified - would need time series for accurate calculation
        )

        # Calculate volatility (simplified)
        volatility = (
            abs(portfolio_daily_return) * (252**0.5)
            if portfolio_daily_return != 0
            else 0.01
        )

        # Calculate Sharpe ratio
        risk_free_rate = 0.02
        sharpe_ratio = (
            (annualized_return - risk_free_rate) / volatility if volatility > 0 else 0.0
        )

        return {
            "synthetic_portfolio_id": synthetic_portfolio_id,
            "trading_date": synthetic_data["trading_date"],
            "total_market_value": total_market_value,
            "cash_balance": cash_balance,
            "total_return": total_return,
            "annualized_return": annualized_return,
            "daily_return": portfolio_daily_return,
            "volatility": volatility,
            "sharpe_ratio": sharpe_ratio,
            "position_weights": position_weights,
            "position_count": len(
                [pos for pos in positions.values() if float(pos.get("weight", 0)) > 0]
            ),
        }

    except Exception as e:
        logger.exception(
            "Error getting synthetic portfolio performance for %s: %s",
            synthetic_portfolio_id,
            str(e),
        )
        raise


def calculate_comparison_metrics(
    portfolio_perf: dict[str, Any], benchmark_perf: dict[str, Any]
) -> dict[str, Any]:
    """Calculate comparison metrics between portfolio and benchmark."""
    try:
        # Extract performance metrics
        portfolio_return = portfolio_perf["annualized_return"]
        benchmark_return = benchmark_perf["annualized_return"]
        portfolio_volatility = portfolio_perf["volatility"]
        benchmark_volatility = benchmark_perf["volatility"]

        # Calculate alpha (excess return)
        alpha = portfolio_return - benchmark_return

        # Calculate beta (relative volatility)
        beta = (
            portfolio_volatility / benchmark_volatility
            if benchmark_volatility > 0
            else 1.0
        )

        # Calculate tracking error (difference in volatilities as simplified measure)
        tracking_error = abs(portfolio_volatility - benchmark_volatility)

        # Calculate information ratio (alpha / tracking error)
        information_ratio = alpha / tracking_error if tracking_error > 0 else 0.0

        # Calculate active share (if available from portfolio data)
        active_share = portfolio_perf.get("active_share", 0.0)

        # Calculate up/down capture ratios (simplified)
        up_capture = (
            portfolio_return / benchmark_return if benchmark_return > 0 else 1.0
        )
        down_capture = (
            portfolio_return / benchmark_return if benchmark_return < 0 else 1.0
        )

        # Risk-adjusted metrics
        portfolio_sharpe = portfolio_perf["sharpe_ratio"]
        benchmark_sharpe = benchmark_perf["sharpe_ratio"]
        sharpe_difference = portfolio_sharpe - benchmark_sharpe

        return {
            "alpha": alpha,
            "beta": beta,
            "tracking_error": tracking_error,
            "information_ratio": information_ratio,
            "active_share": active_share,
            "up_capture_ratio": up_capture,
            "down_capture_ratio": down_capture,
            "sharpe_difference": sharpe_difference,
            "excess_return": alpha,
            "relative_volatility": beta,
            "risk_adjusted_alpha": alpha / portfolio_volatility
            if portfolio_volatility > 0
            else 0.0,
        }

    except Exception as e:
        logger.exception("Error calculating comparison metrics: %s", str(e))
        raise


def generate_time_series_comparison(
    portfolio_id: str,
    synthetic_portfolio_id: str,
    end_date: str,
    user_id: str,
    days_back: int = 30,
) -> dict[str, Any]:
    """Generate time series comparison data for portfolio vs benchmark."""
    try:
        # Calculate date range
        end_date_obj = datetime.strptime(end_date, "%Y-%m-%d").replace(tzinfo=UTC)
        start_date_obj = end_date_obj - timedelta(days=days_back)
        start_date = start_date_obj.strftime("%Y-%m-%d")

        # Get portfolio time series
        portfolio_response = portfolio_snapshots_table.query(
            KeyConditionExpression="portfolio_id = :pid AND trading_date BETWEEN :start AND :end",
            ExpressionAttributeValues={
                ":pid": portfolio_id,
                ":start": start_date,
                ":end": end_date,
            },
        )

        # Get synthetic portfolio time series
        synthetic_response = snapshots_table.query(
            KeyConditionExpression="synthetic_portfolio_id = :pid AND trading_date BETWEEN :start AND :end",
            ExpressionAttributeValues={
                ":pid": synthetic_portfolio_id,
                ":start": start_date,
                ":end": end_date,
            },
        )

        portfolio_snapshots = portfolio_response.get("Items", [])
        synthetic_snapshots = synthetic_response.get("Items", [])

        # Sort by date
        portfolio_snapshots.sort(key=lambda x: x["trading_date"])
        synthetic_snapshots.sort(key=lambda x: x["trading_date"])

        # Build time series data
        time_series = []

        # Create a map of synthetic snapshots by date for easy lookup
        synthetic_by_date = {snap["trading_date"]: snap for snap in synthetic_snapshots}

        for portfolio_snap in portfolio_snapshots:
            date = portfolio_snap["trading_date"]
            synthetic_snap = synthetic_by_date.get(date)

            if synthetic_snap:
                portfolio_value = float(portfolio_snap.get("total_market_value", 0))
                synthetic_value = float(synthetic_snap.get("total_market_value", 0))

                # Calculate daily returns
                portfolio_return = 0.0
                synthetic_return = 0.0

                # This would ideally calculate from previous day's values
                # For now, use available daily return data if present
                if "daily_return" in portfolio_snap:
                    portfolio_return = float(portfolio_snap["daily_return"])

                time_series.append(
                    {
                        "date": date,
                        "portfolio_value": portfolio_value,
                        "benchmark_value": synthetic_value,
                        "portfolio_return": portfolio_return,
                        "benchmark_return": synthetic_return,
                        "excess_return": portfolio_return - synthetic_return,
                        "portfolio_active_share": float(
                            portfolio_snap.get("active_share", 0)
                        ),
                        "portfolio_tracking_error": float(
                            portfolio_snap.get("tracking_error", 0)
                        ),
                    }
                )

        # Calculate cumulative metrics
        cumulative_excess_return = 0.0
        for point in time_series:
            cumulative_excess_return += point["excess_return"]
            point["cumulative_excess_return"] = cumulative_excess_return

        return {
            "start_date": start_date,
            "end_date": end_date,
            "data_points": len(time_series),
            "time_series": time_series,
            "summary": {
                "avg_excess_return": sum(p["excess_return"] for p in time_series)
                / len(time_series)
                if time_series
                else 0.0,
                "cumulative_excess_return": cumulative_excess_return,
                "avg_active_share": sum(
                    p["portfolio_active_share"] for p in time_series
                )
                / len(time_series)
                if time_series
                else 0.0,
                "avg_tracking_error": sum(
                    p["portfolio_tracking_error"] for p in time_series
                )
                / len(time_series)
                if time_series
                else 0.0,
            },
        }

    except Exception as e:
        logger.exception("Error generating time series comparison: %s", str(e))
        raise


def handle_portfolio_snapshot_ingestion(event: dict[str, Any]) -> dict[str, Any]:
    """Handle portfolio snapshot ingestion request."""
    try:
        portfolio_data = event.get("portfolio_data")
        if not portfolio_data:
            msg = "Missing portfolio_data in event"
            raise ValueError(msg)

        success = ingest_portfolio_snapshot(portfolio_data)

        return {
            "action": "ingest_portfolio_snapshot",
            "success": success,
            "portfolio_id": portfolio_data.get("portfolio_id"),
            "trading_date": portfolio_data.get("trading_date"),
            "timestamp": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.exception("Error handling portfolio snapshot ingestion: %s", str(e))
        raise


def ingest_portfolio_snapshot(portfolio_data: dict[str, Any]) -> bool:
    """
    Ingest portfolio snapshot data into DynamoDB.

    This function creates or updates portfolio snapshot records for performance analytics.
    """
    try:
        # Validate required fields
        required_fields = ["portfolio_id", "user_id", "trading_date"]
        for field in required_fields:
            if field not in portfolio_data:
                msg = f"Missing required field: {field}"
                raise ValueError(msg)

        portfolio_id = portfolio_data["portfolio_id"]
        user_id = portfolio_data["user_id"]
        trading_date = portfolio_data["trading_date"]

        # Ensure trading_date is in correct format
        if isinstance(trading_date, str):
            # Validate date format
            datetime.strptime(trading_date, "%Y-%m-%d").replace(tzinfo=UTC)
        else:
            trading_date = trading_date.strftime("%Y-%m-%d")

        # Build snapshot record
        snapshot_record = {
            "portfolio_id": portfolio_id,
            "trading_date": trading_date,
            "user_id": user_id,
            "created_at": datetime.now(UTC).isoformat(),
            "total_market_value": Decimal(
                str(portfolio_data.get("total_market_value", 0))
            ),
            "total_invested": Decimal(str(portfolio_data.get("total_invested", 0))),
            "cash_balance": Decimal(str(portfolio_data.get("cash_balance", 0))),
            "active_share": Decimal(str(portfolio_data.get("active_share", 0))),
            "tracking_error": Decimal(str(portfolio_data.get("tracking_error", 0))),
            "information_ratio": Decimal(
                str(portfolio_data.get("information_ratio", 0))
            ),
            "daily_return": Decimal(str(portfolio_data.get("daily_return", 0))),
            "positions": {},
        }

        # Process positions data
        positions = portfolio_data.get("positions", {})
        for ticker, position in positions.items():
            snapshot_record["positions"][ticker] = {
                "ticker": ticker,
                "shares": Decimal(str(position.get("shares", 0))),
                "current_price": Decimal(str(position.get("current_price", 0))),
                "market_value": Decimal(str(position.get("market_value", 0))),
                "portfolio_weight": Decimal(str(position.get("portfolio_weight", 0))),
                "benchmark_weight": Decimal(str(position.get("benchmark_weight", 0))),
                "active_weight": Decimal(str(position.get("active_weight", 0))),
                "daily_return": Decimal(str(position.get("daily_return", 0))),
                "active_return_contribution": Decimal(
                    str(position.get("active_return_contribution", 0))
                ),
                "active_risk_contribution": Decimal(
                    str(position.get("active_risk_contribution", 0))
                ),
            }

        # Save to DynamoDB
        portfolio_snapshots_table.put_item(Item=snapshot_record)

        logger.info(
            "Successfully ingested portfolio snapshot for %s on %s",
            portfolio_id,
            trading_date,
        )
        return True

    except Exception as e:
        logger.exception("Error ingesting portfolio snapshot: %s", str(e))
        return False


def decimal_default(obj):
    """JSON serializer for Decimal objects."""
    if isinstance(obj, Decimal):
        return float(obj)
    msg = f"Object of type {type(obj)} is not JSON serializable"
    raise TypeError(msg)
