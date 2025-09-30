"""
Value objects for Lambda domain models.

Lightweight enumerations and value objects optimized for AWS Lambda environment.
"""

from enum import StrEnum


class TransactionType(StrEnum):
    """Enumeration for transaction types."""

    BUY = "buy"
    SELL = "sell"
    DIVIDEND = "dividend"
    CASH_IN = "cash_in"  # Cash deposit
    CASH_OUT = "cash_out"  # Cash withdrawal


# Custom Exceptions
class InsufficientFundsError(Exception):
    """Raised when a transaction would result in negative cash balance."""

    def __init__(self, required_amount: float, available_balance: float) -> None:
        self.required_amount = required_amount
        self.available_balance = available_balance
        super().__init__(
            f"Insufficient funds: Required ${required_amount:.2f}, "
            f"Available ${available_balance:.2f}"
        )


class TransactionLoadingError(Exception):
    """Base exception for transaction loading errors."""


class InvalidTransactionDataError(TransactionLoadingError):
    """Exception raised when transaction data is invalid."""


class MissingMarketDataError(TransactionLoadingError):
    """Exception raised when market data is missing for a ticker."""


class InvalidTransactionPriceError(TransactionLoadingError):
    """Exception raised when a transaction price is outside market range."""
