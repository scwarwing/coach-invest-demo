"""
Validation utilities for AWS Lambda functions.

Provides common validation functions for Lambda input validation.
"""

import re
from datetime import UTC, datetime
from typing import Any

from backend.shared.utils.error_handling import ValidationError

# Constants
MAX_USER_ID_LENGTH = 100
MAX_TICKER_LENGTH = 10
MAX_QUERY_LIMIT = 1000
ALLOCATION_TOLERANCE = 0.01
MIN_MASK_LENGTH = 8

# Error messages
PORTFOLIO_ID_INVALID_CHARS = "Portfolio ID contains invalid characters"
USER_ID_REQUIRED = "User ID must be a non-empty string"
USER_ID_TOO_LONG = "User ID must be 100 characters or less"
USER_ID_INVALID_CHARS = "User ID contains invalid characters"
TICKER_REQUIRED = "Ticker must be a non-empty string"
TICKER_TOO_LONG = "Ticker must be 10 characters or less"
TICKER_INVALID_CHARS = "Ticker contains invalid characters"


class LambdaValidator:
    """
    Validation utilities for Lambda functions.
    """

    @staticmethod
    def validate_portfolio_id(portfolio_id: str) -> str:
        """
        Validate portfolio ID format.

        Args:
            portfolio_id: Portfolio ID to validate

        Returns:
            Validated portfolio ID

        Raises:
            ValidationError: If portfolio ID is invalid
        """
        if not portfolio_id or not isinstance(portfolio_id, str):
            msg = "Portfolio ID must be a non-empty string"
            raise ValidationError(msg) from None

        if len(portfolio_id) > MAX_USER_ID_LENGTH:
            msg = "Portfolio ID must be 100 characters or less"
            raise ValidationError(msg) from None

        # Basic UUID or alphanumeric validation
        if not re.match(r"^[a-zA-Z0-9_-]+$", portfolio_id):
            raise ValidationError(PORTFOLIO_ID_INVALID_CHARS) from None

        return portfolio_id.strip()

    @staticmethod
    def validate_user_id(user_id: str) -> str:
        """
        Validate user ID format.

        Args:
            user_id: User ID to validate

        Returns:
            Validated user ID

        Raises:
            ValidationError: If user ID is invalid
        """
        if not user_id or not isinstance(user_id, str):
            msg = "User ID must be a non-empty string"
            raise ValidationError(msg) from None

        if len(user_id) > MAX_USER_ID_LENGTH:
            msg = "User ID must be 100 characters or less"
            raise ValidationError(msg) from None

        # Basic alphanumeric validation
        if not re.match(r"^[a-zA-Z0-9_@.-]+$", user_id):
            msg = "User ID contains invalid characters"
            raise ValidationError(msg) from None

        return user_id.strip()

    @staticmethod
    def validate_ticker(ticker: str) -> str:
        """
        Validate stock ticker format.

        Args:
            ticker: Stock ticker to validate

        Returns:
            Validated ticker (uppercase)

        Raises:
            ValidationError: If ticker is invalid
        """
        if not ticker or not isinstance(ticker, str):
            msg = "Ticker must be a non-empty string"
            raise ValidationError(msg) from None

        ticker = ticker.strip().upper()

        if len(ticker) > MAX_TICKER_LENGTH:
            msg = "Ticker must be 10 characters or less"
            raise ValidationError(msg) from None

        # Allow alphanumeric and common symbols
        if not re.match(r"^[A-Z0-9.-]+$", ticker):
            msg = "Ticker contains invalid characters"
            raise ValidationError(msg) from None

        return ticker

    @staticmethod
    def validate_date_string(date_string: str, field_name: str = "date") -> datetime:
        """
        Validate and parse date string.

        Args:
            date_string: Date string to validate (YYYY-MM-DD format)
            field_name: Name of the field for error messages

        Returns:
            Parsed datetime object

        Raises:
            ValidationError: If date string is invalid
        """
        if not date_string or not isinstance(date_string, str):
            msg = f"{field_name} must be a non-empty string"
            raise ValidationError(msg) from None

        try:
            # Try ISO format first
            return datetime.fromisoformat(date_string)
        except ValueError:
            try:
                # Try YYYY-MM-DD format
                return datetime.strptime(date_string, "%Y-%m-%d").replace(tzinfo=UTC)
            except ValueError:
                msg = f"{field_name} must be in YYYY-MM-DD or ISO format"
                raise ValidationError(msg) from None

    @staticmethod
    def validate_positive_number(
        value: float, field_name: str = "value", allow_zero: bool = False
    ) -> int | float:
        """
        Validate positive number.

        Args:
            value: Number to validate
            field_name: Name of the field for error messages
            allow_zero: Whether to allow zero values

        Returns:
            Validated number

        Raises:
            ValidationError: If number is invalid
        """
        if not isinstance(value, int | float):
            msg = f"{field_name} must be a number"
            raise ValidationError(msg) from None

        if allow_zero and value < 0:
            msg = f"{field_name} must be non-negative"
            raise ValidationError(msg) from None
        if not allow_zero and value <= 0:
            msg = f"{field_name} must be positive"
            raise ValidationError(msg) from None

        return value

    @staticmethod
    def validate_percentage(value: float, field_name: str = "percentage") -> float:
        """
        Validate percentage value (0.0 to 1.0).

        Args:
            value: Percentage to validate
            field_name: Name of the field for error messages

        Returns:
            Validated percentage

        Raises:
            ValidationError: If percentage is invalid
        """
        if not isinstance(value, int | float):
            msg = f"{field_name} must be a number"
            raise ValidationError(msg) from None

        if value < 0.0 or value > 1.0:
            msg = f"{field_name} must be between 0.0 and 1.0"
            raise ValidationError(msg) from None

        return float(value)

    @staticmethod
    def validate_allocation_weights(allocations: dict[str, float]) -> dict[str, float]:
        """
        Validate allocation weights dictionary.

        Args:
            allocations: Dictionary of ticker -> weight mappings

        Returns:
            Validated allocations

        Raises:
            ValidationError: If allocations are invalid
        """
        if not isinstance(allocations, dict):
            msg = "Allocations must be a dictionary"
            raise ValidationError(msg) from None

        if not allocations:
            msg = "Allocations cannot be empty"
            raise ValidationError(msg) from None

        validated_allocations = {}
        total_weight = 0.0

        for ticker, weight in allocations.items():
            # Validate ticker
            validated_ticker = LambdaValidator.validate_ticker(ticker)

            # Validate weight
            validated_weight = LambdaValidator.validate_percentage(
                weight, f"weight for {ticker}"
            )

            validated_allocations[validated_ticker] = validated_weight
            total_weight += validated_weight

        # Check total weight
        if abs(total_weight - 1.0) > ALLOCATION_TOLERANCE:  # 1% tolerance
            msg = f"Allocation weights must sum to 1.0, got {total_weight:.3f}"
            raise ValidationError(msg) from None

        return validated_allocations

    @staticmethod
    def validate_analysis_period(period: str) -> str:
        """
        Validate analysis period.

        Args:
            period: Analysis period to validate

        Returns:
            Validated period

        Raises:
            ValidationError: If period is invalid
        """
        valid_periods = ["1D", "1W", "1M", "3M", "6M", "1Y"]

        if not period or not isinstance(period, str):
            msg = "Analysis period must be a non-empty string"
            raise ValidationError(msg) from None

        period = period.upper()

        if period not in valid_periods:
            msg = f"Analysis period must be one of: {', '.join(valid_periods)}"
            raise ValidationError(msg) from None

        return period

    @staticmethod
    def validate_rebalance_frequency(frequency: str) -> str:
        """
        Validate rebalance frequency.

        Args:
            frequency: Rebalance frequency to validate

        Returns:
            Validated frequency

        Raises:
            ValidationError: If frequency is invalid
        """
        valid_frequencies = ["daily", "weekly", "monthly", "quarterly"]

        if not frequency or not isinstance(frequency, str):
            msg = "Rebalance frequency must be a non-empty string"
            raise ValidationError(msg) from None

        frequency = frequency.lower()

        if frequency not in valid_frequencies:
            msg = f"Rebalance frequency must be one of: {', '.join(valid_frequencies)}"
            raise ValidationError(msg) from None

        return frequency

    @staticmethod
    def validate_skill_score(score: float, field_name: str = "skill score") -> float:
        """
        Validate skill score (0.0 to 1.0).

        Args:
            score: Skill score to validate
            field_name: Name of the field for error messages

        Returns:
            Validated skill score

        Raises:
            ValidationError: If skill score is invalid
        """
        return LambdaValidator.validate_percentage(score, field_name)

    @staticmethod
    def validate_market_prices(prices: dict[str, float]) -> dict[str, float]:
        """
        Validate market prices dictionary.

        Args:
            prices: Dictionary of ticker -> price mappings

        Returns:
            Validated prices

        Raises:
            ValidationError: If prices are invalid
        """
        if not isinstance(prices, dict):
            msg = "Market prices must be a dictionary"
            raise ValidationError(msg) from None

        validated_prices = {}

        for ticker, price in prices.items():
            # Validate ticker
            validated_ticker = LambdaValidator.validate_ticker(ticker)

            # Validate price
            validated_price = LambdaValidator.validate_positive_number(
                price, f"price for {ticker}", allow_zero=False
            )

            validated_prices[validated_ticker] = validated_price

        return validated_prices

    @staticmethod
    def validate_lambda_event_action(
        event: dict[str, Any], valid_actions: list[str]
    ) -> str:
        """
        Validate Lambda event action.

        Args:
            event: Lambda event dictionary
            valid_actions: List of valid action values

        Returns:
            Validated action

        Raises:
            ValidationError: If action is invalid
        """
        if "action" not in event:
            msg = "Missing required field: action"
            raise ValidationError(msg) from None

        action = event["action"]

        if not isinstance(action, str):
            msg = "Action must be a string"
            raise ValidationError(msg) from None

        if action not in valid_actions:
            msg = f"Action must be one of: {', '.join(valid_actions)}"
            raise ValidationError(msg) from None

        return action

    @staticmethod
    def validate_pagination_params(
        limit: int | None = None, offset: int | None = None
    ) -> dict[str, int]:
        """
        Validate pagination parameters.

        Args:
            limit: Maximum number of items to return
            offset: Number of items to skip

        Returns:
            Dictionary with validated pagination params

        Raises:
            ValidationError: If pagination params are invalid
        """
        validated_params = {}

        if limit is not None:
            if not isinstance(limit, int) or limit <= 0:
                msg = "Limit must be a positive integer"
                raise ValidationError(msg) from None
            if limit > MAX_QUERY_LIMIT:
                msg = "Limit cannot exceed 1000"
                raise ValidationError(msg) from None
            validated_params["limit"] = limit
        else:
            validated_params["limit"] = 100  # Default limit

        if offset is not None:
            if not isinstance(offset, int) or offset < 0:
                msg = "Offset must be a non-negative integer"
                raise ValidationError(msg) from None
            validated_params["offset"] = offset
        else:
            validated_params["offset"] = 0  # Default offset

        return validated_params
