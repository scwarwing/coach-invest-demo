"""
Data validation service for AWS Lambda functions.

Provides comprehensive data validation for portfolio and performance analytics data.
"""

from typing import Any

from backend.shared.utils.validation_utils import LambdaValidator


class LambdaDataValidator:
    """
    Data validator optimized for Lambda functions.

    Provides validation for portfolio data, market data, and analytics inputs.
    """

    def __init__(self) -> None:
        """Initialize the data validator."""
        self.validator = LambdaValidator()

    def validate_portfolio_data(
        self, portfolio_data: dict[str, Any]
    ) -> tuple[bool, list[str]]:
        """
        Validate portfolio data structure and values.

        Args:
            portfolio_data: Portfolio data dictionary

        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []

        try:
            # Required fields
            required_fields = ["user_id", "name", "positions"]
            for field in required_fields:
                if field not in portfolio_data:
                    errors.append(f"Missing required field: {field}")

            # Validate user_id
            if "user_id" in portfolio_data:
                try:
                    self.validator.validate_user_id(portfolio_data["user_id"])
                except Exception as e:
                    errors.append(f"Invalid user_id: {e!s}")

            # Validate positions
            if "positions" in portfolio_data:
                positions_errors = self._validate_positions_data(
                    portfolio_data["positions"]
                )
                errors.extend(positions_errors)

            # Validate cash balance
            if "cash_balance" in portfolio_data:
                try:
                    cash_balance = float(portfolio_data["cash_balance"])
                    if cash_balance < 0:
                        errors.append("Cash balance cannot be negative")
                except (ValueError, TypeError):
                    errors.append("Cash balance must be a number")

            # Validate weights if present
            if "positions" in portfolio_data:
                weight_errors = self._validate_portfolio_weights(
                    portfolio_data["positions"]
                )
                errors.extend(weight_errors)

        except Exception as e:
            errors.append(f"Validation error: {e!s}")

        return len(errors) == 0, errors

    def _validate_positions_data(self, positions_data: Any) -> list[str]:
        """Validate positions data structure."""
        errors = []

        if not isinstance(positions_data, dict):
            errors.append("Positions must be a dictionary")
            return errors

        for ticker, position_data in positions_data.items():
            # Validate ticker
            try:
                self.validator.validate_ticker(ticker)
            except Exception as e:
                errors.append(f"Invalid ticker '{ticker}': {e!s}")

            # Validate position data
            if not isinstance(position_data, dict):
                errors.append(f"Position data for {ticker} must be a dictionary")
                continue

            # Required position fields
            required_position_fields = [
                "shares",
                "avg_cost",
                "total_invested",
                "current_price",
            ]
            for field in required_position_fields:
                if field not in position_data:
                    errors.append(
                        f"Missing required field '{field}' for position {ticker}"
                    )
                else:
                    try:
                        value = float(position_data[field])
                        if (
                            field
                            in ["shares", "avg_cost", "total_invested", "current_price"]
                            and value < 0
                        ):
                            errors.append(
                                f"Field '{field}' for position {ticker} cannot be negative"
                            )
                    except (ValueError, TypeError):
                        errors.append(
                            f"Field '{field}' for position {ticker} must be a number"
                        )

        return errors

    def _validate_portfolio_weights(self, positions_data: dict[str, Any]) -> list[str]:
        """Validate portfolio weights consistency."""
        errors = []

        total_weight = 0.0

        for ticker, position_data in positions_data.items():
            if "portfolio_weight" in position_data:
                try:
                    weight = float(position_data["portfolio_weight"])
                    if weight < 0 or weight > 1:
                        errors.append(
                            f"Portfolio weight for {ticker} must be between 0 and 1"
                        )
                    total_weight += weight
                except (ValueError, TypeError):
                    errors.append(f"Portfolio weight for {ticker} must be a number")

        # Check total weight (allow some tolerance)
        if total_weight > 0 and abs(total_weight - 1.0) > 0.05:  # 5% tolerance
            errors.append(
                f"Portfolio weights sum to {total_weight:.3f}, should be close to 1.0"
            )

        return errors

    def validate_market_data(
        self, market_data: dict[str, Any]
    ) -> tuple[bool, list[str]]:
        """
        Validate market data structure and values.

        Args:
            market_data: Market data dictionary

        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []

        try:
            if not isinstance(market_data, dict):
                errors.append("Market data must be a dictionary")
                return False, errors

            for ticker, price_data in market_data.items():
                # Validate ticker
                try:
                    self.validator.validate_ticker(ticker)
                except Exception as e:
                    errors.append(f"Invalid ticker '{ticker}': {e!s}")

                # Validate price data
                if isinstance(price_data, int | float):
                    # Simple price value
                    if price_data <= 0:
                        errors.append(f"Price for {ticker} must be positive")
                elif isinstance(price_data, dict):
                    # Detailed price data
                    if "price" in price_data:
                        try:
                            price = float(price_data["price"])
                            if price <= 0:
                                errors.append(f"Price for {ticker} must be positive")
                        except (ValueError, TypeError):
                            errors.append(f"Price for {ticker} must be a number")
                    else:
                        errors.append(f"Missing price field for {ticker}")
                else:
                    errors.append(f"Invalid price data format for {ticker}")

        except Exception as e:
            errors.append(f"Market data validation error: {e!s}")

        return len(errors) == 0, errors

    def validate_behavioral_attribution_data(
        self, attribution_data: dict[str, Any]
    ) -> tuple[bool, list[str]]:
        """
        Validate behavioral attribution data.

        Args:
            attribution_data: Behavioral attribution data dictionary

        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []

        try:
            # Required fields
            required_fields = [
                "portfolio_id",
                "buying_performance",
                "sizing_performance",
                "selling_performance",
            ]
            for field in required_fields:
                if field not in attribution_data:
                    errors.append(f"Missing required field: {field}")

            # Validate portfolio_id
            if "portfolio_id" in attribution_data:
                try:
                    self.validator.validate_portfolio_id(
                        attribution_data["portfolio_id"]
                    )
                except Exception as e:
                    errors.append(f"Invalid portfolio_id: {e!s}")

            # Validate skill scores
            skill_fields = ["overall_skill_score"]
            for field in skill_fields:
                if field in attribution_data:
                    try:
                        score = float(attribution_data[field])
                        if score < 0 or score > 1:
                            errors.append(
                                f"Skill score '{field}' must be between 0 and 1"
                            )
                    except (ValueError, TypeError):
                        errors.append(f"Skill score '{field}' must be a number")

            # Validate attribution values
            attribution_fields = [
                "buying_attribution",
                "sizing_attribution",
                "selling_attribution",
            ]
            for field in attribution_fields:
                if field in attribution_data:
                    try:
                        float(attribution_data[field])
                    except (ValueError, TypeError):
                        errors.append(f"Attribution field '{field}' must be a number")

            # Validate behavioral metrics
            for behavior_type in [
                "buying_performance",
                "sizing_performance",
                "selling_performance",
            ]:
                if behavior_type in attribution_data:
                    behavior_errors = self._validate_behavior_metrics(
                        attribution_data[behavior_type], behavior_type
                    )
                    errors.extend(behavior_errors)

        except Exception as e:
            errors.append(f"Behavioral attribution validation error: {e!s}")

        return len(errors) == 0, errors

    def _validate_behavior_metrics(
        self, metrics_data: Any, behavior_type: str
    ) -> list[str]:
        """Validate individual behavior metrics."""
        errors = []

        if not isinstance(metrics_data, dict):
            errors.append(f"{behavior_type} must be a dictionary")
            return errors

        # Common score fields that should be between 0 and 1
        score_fields = [
            "price_execution_quality",
            "entry_success_rate",
            "sizing_efficiency_score",
            "concentration_risk_score",
            "diversification_effectiveness",
            "profit_realization_efficiency",
            "loss_cutting_effectiveness",
            "holding_period_optimization",
            "kelly_criterion_adherence",
        ]

        for field in score_fields:
            if field in metrics_data:
                try:
                    score = float(metrics_data[field])
                    if score < 0 or score > 1:
                        errors.append(
                            f"{behavior_type}.{field} must be between 0 and 1"
                        )
                except (ValueError, TypeError):
                    errors.append(f"{behavior_type}.{field} must be a number")

        # Timing score fields that should be between -1 and 1
        timing_fields = [
            "avg_entry_timing_score",
            "exit_timing_score",
            "size_timing_correlation",
        ]

        for field in timing_fields:
            if field in metrics_data:
                try:
                    score = float(metrics_data[field])
                    if score < -1 or score > 1:
                        errors.append(
                            f"{behavior_type}.{field} must be between -1 and 1"
                        )
                except (ValueError, TypeError):
                    errors.append(f"{behavior_type}.{field} must be a number")

        # Count fields that should be non-negative integers
        count_fields = [
            "total_entries",
            "profitable_entries",
            "total_exits",
            "profitable_exits",
        ]

        for field in count_fields:
            if field in metrics_data:
                try:
                    count = int(metrics_data[field])
                    if count < 0:
                        errors.append(f"{behavior_type}.{field} must be non-negative")
                except (ValueError, TypeError):
                    errors.append(f"{behavior_type}.{field} must be an integer")

        return errors

    def validate_synthetic_portfolio_data(
        self, synthetic_data: dict[str, Any]
    ) -> tuple[bool, list[str]]:
        """
        Validate synthetic portfolio data.

        Args:
            synthetic_data: Synthetic portfolio data dictionary

        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []

        try:
            # Required fields
            required_fields = [
                "name",
                "user_id",
                "creation_method",
                "target_allocations",
            ]
            for field in required_fields:
                if field not in synthetic_data:
                    errors.append(f"Missing required field: {field}")

            # Validate user_id
            if "user_id" in synthetic_data:
                try:
                    self.validator.validate_user_id(synthetic_data["user_id"])
                except Exception as e:
                    errors.append(f"Invalid user_id: {e!s}")

            # Validate creation_method
            if "creation_method" in synthetic_data:
                valid_methods = ["user_defined", "llm_generated"]
                if synthetic_data["creation_method"] not in valid_methods:
                    errors.append(
                        f"Creation method must be one of: {', '.join(valid_methods)}"
                    )

            # Validate target_allocations
            if "target_allocations" in synthetic_data:
                try:
                    allocations = synthetic_data["target_allocations"]
                    self.validator.validate_allocation_weights(allocations)
                except Exception as e:
                    errors.append(f"Invalid target allocations: {e!s}")

            # Validate rebalance_frequency
            if "rebalance_frequency" in synthetic_data:
                try:
                    self.validator.validate_rebalance_frequency(
                        synthetic_data["rebalance_frequency"]
                    )
                except Exception as e:
                    errors.append(f"Invalid rebalance frequency: {e!s}")

            # Validate base_portfolio_value
            if "base_portfolio_value" in synthetic_data:
                try:
                    value = float(synthetic_data["base_portfolio_value"])
                    if value <= 0:
                        errors.append("Base portfolio value must be positive")
                except (ValueError, TypeError):
                    errors.append("Base portfolio value must be a number")

        except Exception as e:
            errors.append(f"Synthetic portfolio validation error: {e!s}")

        return len(errors) == 0, errors

    def validate_lambda_event_data(
        self, event: dict[str, Any], required_fields: list[str]
    ) -> tuple[bool, list[str]]:
        """
        Validate Lambda event data structure.

        Args:
            event: Lambda event dictionary
            required_fields: List of required field names

        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []

        try:
            # Check required fields
            for field in required_fields:
                if field not in event:
                    errors.append(f"Missing required field: {field}")

            # Validate common fields
            if "action" in event and not isinstance(event["action"], str):
                errors.append("Action must be a string")

            if "user_id" in event:
                try:
                    self.validator.validate_user_id(event["user_id"])
                except Exception as e:
                    errors.append(f"Invalid user_id: {e!s}")

            if "portfolio_id" in event:
                try:
                    self.validator.validate_portfolio_id(event["portfolio_id"])
                except Exception as e:
                    errors.append(f"Invalid portfolio_id: {e!s}")

        except Exception as e:
            errors.append(f"Event validation error: {e!s}")

        return len(errors) == 0, errors

    def create_validation_summary(
        self, validation_results: list[tuple[str, bool, list[str]]]
    ) -> dict[str, Any]:
        """
        Create a summary of multiple validation results.

        Args:
            validation_results: List of (name, is_valid, errors) tuples

        Returns:
            Validation summary dictionary
        """
        total_validations = len(validation_results)
        passed_validations = sum(1 for _, is_valid, _ in validation_results if is_valid)

        all_errors = []
        failed_validations = []

        for name, is_valid, errors in validation_results:
            if not is_valid:
                failed_validations.append(name)
                all_errors.extend([f"{name}: {error}" for error in errors])

        return {
            "total_validations": total_validations,
            "passed_validations": passed_validations,
            "failed_validations": len(failed_validations),
            "success_rate": passed_validations / total_validations
            if total_validations > 0
            else 0.0,
            "failed_validation_names": failed_validations,
            "all_errors": all_errors,
            "is_valid": len(failed_validations) == 0,
        }
