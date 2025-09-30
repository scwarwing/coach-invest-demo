"""
Lightweight Transaction Loading Service for AWS Lambda functions.

Simplified version optimized for Lambda environment with DynamoDB integration.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from backend.shared.domain.portfolio import Transaction
from backend.shared.domain.value_objects import (
    InvalidTransactionDataError,
    TransactionLoadingError,
    TransactionType,
)
from backend.shared.utils.validation_utils import LambdaValidator


class LambdaTransactionLoader:
    """
    Lightweight transaction loader for Lambda functions.

    Handles transaction validation and reformatting without file system dependencies.
    """

    def __init__(self, logger=None) -> None:
        """
        Initialize the transaction loader.

        Args:
            logger: Optional logger instance
        """
        self.logger = logger
        self.validator = LambdaValidator()

    def _log(self, level: str, message: str, **kwargs) -> None:
        """Internal logging method."""
        if self.logger:
            getattr(self.logger, level)(message, **kwargs)

    def fix_transaction_type(self, tx_data: dict[str, Any]) -> dict[str, Any]:
        """Fix common transaction type variations."""
        type_mapping = {
            "Buy": "buy",
            "Sell": "sell",
            "Cash In": "cash_in",
            "Cash Out": "cash_out",
            "Deposit": "cash_in",
            "Withdrawal": "cash_out",
            "BUY": "buy",
            "SELL": "sell",
            "CASH_IN": "cash_in",
            "CASH_OUT": "cash_out",
        }

        if "type" in tx_data:
            tx_type = tx_data["type"]
            if tx_type in type_mapping:
                tx_data["type"] = type_mapping[tx_type]
            elif tx_type not in [t.value for t in TransactionType]:
                msg = f"Invalid transaction type: {tx_type}"
                raise InvalidTransactionDataError(msg)

        return tx_data

    def fix_timestamp(self, tx_data: dict[str, Any]) -> dict[str, Any]:
        """Fix timestamp format issues."""
        if "timestamp" in tx_data:
            timestamp = tx_data["timestamp"]
            if isinstance(timestamp, str):
                try:
                    # ISO format, normalize trailing 'Z' to '+00:00'
                    iso_str = timestamp.replace("Z", "+00:00")
                    tx_data["timestamp"] = datetime.fromisoformat(iso_str)
                except ValueError:
                    try:
                        # Common US format
                        tx_data["timestamp"] = (
                            datetime.strptime(timestamp, "%m/%d/%Y %H:%M:%S")
                            .replace(tzinfo=UTC)
                            .replace(tzinfo=UTC)
                        )
                    except ValueError:
                        try:
                            # Simple date format
                            tx_data["timestamp"] = (
                                datetime.strptime(timestamp, "%Y-%m-%d")
                                .replace(tzinfo=UTC)
                                .replace(tzinfo=UTC)
                            )
                        except ValueError:
                            msg = f"Unable to parse timestamp: {timestamp}"
                            raise InvalidTransactionDataError(msg)
            elif not isinstance(timestamp, datetime):
                msg = f"Invalid timestamp type: {type(timestamp)}"
                raise InvalidTransactionDataError(msg)

        # Ensure timezone
        if (
            isinstance(tx_data.get("timestamp"), datetime)
            and tx_data["timestamp"].tzinfo is None
        ):
            tx_data["timestamp"] = tx_data["timestamp"].replace(tzinfo=UTC)

        return tx_data

    def fix_numeric_fields(self, tx_data: dict[str, Any]) -> dict[str, Any]:
        """Fix numeric field type issues."""
        numeric_fields = ["shares", "price"]

        for field in numeric_fields:
            if field in tx_data:
                value = tx_data[field]
                if isinstance(value, str):
                    try:
                        tx_data[field] = float(value.replace("$", "").replace(",", ""))
                    except ValueError:
                        msg = f"Invalid {field} value: {value}"
                        raise InvalidTransactionDataError(msg)
                elif not isinstance(value, int | float):
                    msg = f"Invalid {field} type: {type(value)}"
                    raise InvalidTransactionDataError(msg)

        return tx_data

    def add_missing_fields(
        self, tx_data: dict[str, Any], user_id: str, portfolio_id: str
    ) -> dict[str, Any]:
        """Add missing required fields with defaults."""
        if "id" not in tx_data:
            tx_data["id"] = str(uuid.uuid4())
        if "user_id" not in tx_data:
            tx_data["user_id"] = user_id
        if "portfolio_id" not in tx_data:
            tx_data["portfolio_id"] = portfolio_id
        if "notes" not in tx_data:
            tx_data["notes"] = None
        if "timestamp" not in tx_data:
            tx_data["timestamp"] = datetime.now(UTC)

        return tx_data

    def validate_single_transaction(self, tx_data: dict[str, Any]) -> Transaction:
        """Validate a single transaction."""
        try:
            return Transaction(**tx_data)
        except ValidationError as e:
            raise InvalidTransactionDataError(str(e))

    def reformat_transaction(
        self, tx_data: dict[str, Any], user_id: str, portfolio_id: str
    ) -> dict[str, Any]:
        """Attempt to reformat a transaction to fix common issues."""
        # Apply all reformatting functions
        tx_data = self.fix_transaction_type(tx_data)
        tx_data = self.fix_timestamp(tx_data)
        tx_data = self.fix_numeric_fields(tx_data)
        return self.add_missing_fields(tx_data, user_id, portfolio_id)

    def validate_transaction_data(
        self, tx_data: dict[str, Any]
    ) -> tuple[bool, list[str]]:
        """
        Validate transaction data structure.

        Args:
            tx_data: Transaction data dictionary

        Returns:
            Tuple of (is_valid, error_messages)
        """
        errors = []

        # Required fields
        required_fields = ["type", "ticker", "shares", "price"]
        for field in required_fields:
            if field not in tx_data:
                errors.append(f"Missing required field: {field}")

        # Validate transaction type
        if "type" in tx_data:
            try:
                TransactionType(tx_data["type"])
            except ValueError:
                errors.append(f"Invalid transaction type: {tx_data['type']}")

        # Validate ticker (skip for cash transactions)
        if "ticker" in tx_data and tx_data.get("type") not in ["cash_in", "cash_out"]:
            try:
                self.validator.validate_ticker(tx_data["ticker"])
            except Exception as e:
                errors.append(f"Invalid ticker: {e!s}")

        # Validate numeric fields
        numeric_fields = ["shares", "price"]
        for field in numeric_fields:
            if field in tx_data:
                try:
                    value = float(tx_data[field])
                    if value <= 0:
                        errors.append(f"{field} must be positive")
                except (ValueError, TypeError):
                    errors.append(f"{field} must be a number")

        return len(errors) == 0, errors

    def load_transactions(
        self,
        transactions_data: list[dict[str, Any]],
        user_id: str,
        portfolio_id: str,
        auto_reformat: bool = True,
    ) -> list[Transaction]:
        """
        Load and validate a list of transactions.

        Args:
            transactions_data: List of transaction dictionaries
            user_id: User identifier
            portfolio_id: Portfolio identifier
            auto_reformat: Whether to attempt automatic reformatting

        Returns:
            List of validated Transaction objects

        Raises:
            TransactionLoadingError: If validation fails
        """
        validated_transactions = []
        validation_errors = []

        for i, tx_data in enumerate(transactions_data):
            try:
                # Pre-process transaction data
                processed_data = tx_data.copy()

                # Apply reformatting if enabled
                if auto_reformat:
                    processed_data = self.reformat_transaction(
                        processed_data, user_id, portfolio_id
                    )

                # Validate the transaction
                transaction = self.validate_single_transaction(processed_data)
                validated_transactions.append(transaction)

            except (InvalidTransactionDataError, ValidationError) as e:
                error_msg = f"Transaction {i + 1}: {e}"
                validation_errors.append(error_msg)

        # If there are validation errors, raise an exception
        if validation_errors:
            error_summary = "\n".join(validation_errors)
            msg = f"Transaction validation failed:\n{error_summary}"
            raise TransactionLoadingError(msg)

        return validated_transactions

    def validate_transaction_batch(
        self, transactions_data: list[dict[str, Any]], user_id: str, portfolio_id: str
    ) -> dict[str, Any]:
        """
        Validate a batch of transactions and return detailed results.

        Args:
            transactions_data: List of transaction dictionaries
            user_id: User identifier
            portfolio_id: Portfolio identifier

        Returns:
            Dictionary with validation results
        """
        result = {
            "valid": True,
            "transactions": [],
            "errors": [],
            "total_count": len(transactions_data),
            "valid_count": 0,
        }

        try:
            transactions = self.load_transactions(
                transactions_data, user_id, portfolio_id
            )
            result["transactions"] = [tx.to_dynamodb_item() for tx in transactions]
            result["valid_count"] = len(transactions)
        except TransactionLoadingError as e:
            result["valid"] = False
            result["errors"] = str(e).split("\n")

        return result

    def get_supported_transaction_types(self) -> list[str]:
        """Get list of supported transaction types."""
        return [t.value for t in TransactionType]

    def create_sample_transactions(
        self, user_id: str, portfolio_id: str
    ) -> list[Transaction]:
        """Create sample transactions for testing."""
        sample_data = [
            {
                "type": "buy",
                "ticker": "AAPL",
                "shares": 100,
                "price": 150.0,
                "timestamp": datetime.now(UTC),
            },
            {
                "type": "buy",
                "ticker": "GOOGL",
                "shares": 50,
                "price": 2000.0,
                "timestamp": datetime.now(UTC),
            },
            {
                "type": "cash_in",
                "ticker": "",
                "shares": 1,
                "price": 10000.0,
                "timestamp": datetime.now(UTC),
            },
        ]

        return self.load_transactions(sample_data, user_id, portfolio_id)
