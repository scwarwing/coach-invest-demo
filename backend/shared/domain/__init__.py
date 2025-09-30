"""
Shared domain models for Lambda functions.

Contains lightweight versions of domain models optimized for AWS Lambda environment.
"""

from backend.shared.domain.behavioral_attribution import (
    BehavioralAttribution,
    BehavioralAttributionTimeSeries,
    BuyingMetrics,
    SellingMetrics,
    SizingMetrics,
)
from backend.shared.domain.factories import (
    BehavioralAttributionFactory,
    PortfolioFactory,
    TransactionFactory,
    create_sample_behavioral_attribution,
    create_sample_portfolio,
)
from backend.shared.domain.portfolio import Portfolio, Position, Transaction
from backend.shared.domain.synthetic_portfolio import (
    SyntheticPortfolio,
    SyntheticPortfolioSnapshot,
)
from backend.shared.domain.value_objects import (
    InsufficientFundsError,
    InvalidTransactionDataError,
    InvalidTransactionPriceError,
    MissingMarketDataError,
    TransactionLoadingError,
    TransactionType,
)

__all__ = [
    "BehavioralAttribution",
    "BehavioralAttributionFactory",
    "BehavioralAttributionTimeSeries",
    "BuyingMetrics",
    "InsufficientFundsError",
    "InvalidTransactionDataError",
    "InvalidTransactionPriceError",
    "MissingMarketDataError",
    "Portfolio",
    "PortfolioFactory",
    "Position",
    "SellingMetrics",
    "SizingMetrics",
    "SyntheticPortfolio",
    "SyntheticPortfolioSnapshot",
    "Transaction",
    "TransactionFactory",
    "TransactionLoadingError",
    "TransactionType",
    "create_sample_behavioral_attribution",
    "create_sample_portfolio",
]
