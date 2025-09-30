"""
Model conversion utilities between local and Lambda domain models.

Provides conversion functions to transform between the full-featured local domain models
and the lightweight Lambda-compatible versions.
"""

from typing import Any

# Import local domain models
try:
    from backend.domain.models.behavioral_attribution import (
        BehavioralAttribution as LocalBehavioralAttribution,
    )
    from backend.domain.models.behavioral_attribution import (
        BehavioralAttributionTimeSeries as LocalBehavioralAttributionTimeSeries,
    )
    from backend.domain.models.behavioral_attribution import (
        BuyingMetrics as LocalBuyingMetrics,
    )
    from backend.domain.models.behavioral_attribution import (
        SellingMetrics as LocalSellingMetrics,
    )
    from backend.domain.models.behavioral_attribution import (
        SizingMetrics as LocalSizingMetrics,
    )
    from backend.domain.models.portfolio import (
        Portfolio as LocalPortfolio,
    )
    from backend.domain.models.portfolio import (
        Position as LocalPosition,
    )
    from backend.domain.models.portfolio import (
        Transaction as LocalTransaction,
    )
    from backend.domain.models.synthetic_portfolio import (
        SyntheticPortfolio as LocalSyntheticPortfolio,
    )
    from backend.domain.models.synthetic_portfolio import (
        SyntheticPortfolioSnapshot as LocalSyntheticPortfolioSnapshot,
    )
    from backend.domain.models.synthetic_portfolio import (
        SyntheticPortfolioTimeSeries as LocalSyntheticPortfolioTimeSeries,
    )
    from backend.domain.value_objects.enums import (
        TransactionType as LocalTransactionType,
    )
except ImportError:
    # Handle case where local models are not available (e.g., in Lambda environment)
    LocalBehavioralAttribution = None
    LocalBehavioralAttributionTimeSeries = None
    LocalBuyingMetrics = None
    LocalSellingMetrics = None
    LocalSizingMetrics = None
    LocalPortfolio = None
    LocalPosition = None
    LocalTransaction = None
    LocalSyntheticPortfolio = None
    LocalSyntheticPortfolioSnapshot = None
    LocalSyntheticPortfolioTimeSeries = None
    LocalTransactionType = None

# Import Lambda domain models - use fallback imports for Lambda layer compatibility
try:
    # Try relative imports first (for local development)
    from backend.shared.domain.behavioral_attribution import (
        BehavioralAttribution as LambdaBehavioralAttribution,
    )
    from backend.shared.domain.behavioral_attribution import (
        BehavioralAttributionTimeSeries as LambdaBehavioralAttributionTimeSeries,
    )
    from backend.shared.domain.behavioral_attribution import (
        BuyingMetrics as LambdaBuyingMetrics,
    )
    from backend.shared.domain.behavioral_attribution import (
        SellingMetrics as LambdaSellingMetrics,
    )
    from backend.shared.domain.behavioral_attribution import (
        SizingMetrics as LambdaSizingMetrics,
    )
    from backend.shared.domain.portfolio import Portfolio as LambdaPortfolio
    from backend.shared.domain.portfolio import Position as LambdaPosition
    from backend.shared.domain.portfolio import Transaction as LambdaTransaction
    from backend.shared.domain.synthetic_portfolio import (
        SyntheticPortfolio as LambdaSyntheticPortfolio,
    )
    from backend.shared.domain.synthetic_portfolio import (
        SyntheticPortfolioSnapshot as LambdaSyntheticPortfolioSnapshot,
    )
    from backend.shared.domain.synthetic_portfolio import (
        SyntheticPortfolioTimeSeries as LambdaSyntheticPortfolioTimeSeries,
    )
    from backend.shared.domain.value_objects import (
        TransactionType as LambdaTransactionType,
    )
except ImportError:
    # Fallback for Lambda layer imports (direct module names)
    try:
        from behavioral_attribution import (
            BehavioralAttribution as LambdaBehavioralAttribution,
        )
        from behavioral_attribution import (
            BehavioralAttributionTimeSeries as LambdaBehavioralAttributionTimeSeries,
        )
        from behavioral_attribution import (
            BuyingMetrics as LambdaBuyingMetrics,
        )
        from behavioral_attribution import (
            SellingMetrics as LambdaSellingMetrics,
        )
        from behavioral_attribution import (
            SizingMetrics as LambdaSizingMetrics,
        )
        from portfolio import (
            Portfolio as LambdaPortfolio,
        )
        from portfolio import (
            Position as LambdaPosition,
        )
        from portfolio import (
            Transaction as LambdaTransaction,
        )
        from synthetic_portfolio import (
            SyntheticPortfolio as LambdaSyntheticPortfolio,
        )
        from synthetic_portfolio import (
            SyntheticPortfolioSnapshot as LambdaSyntheticPortfolioSnapshot,
        )
        from synthetic_portfolio import (
            SyntheticPortfolioTimeSeries as LambdaSyntheticPortfolioTimeSeries,
        )
        from value_objects import TransactionType as LambdaTransactionType
    except ImportError:
        # Final fallback - set to None if not available
        LambdaBehavioralAttribution = None
        LambdaBehavioralAttributionTimeSeries = None
        LambdaBuyingMetrics = None
        LambdaSellingMetrics = None
        LambdaSizingMetrics = None
        LambdaPortfolio = None
        LambdaPosition = None
        LambdaTransaction = None
        LambdaSyntheticPortfolio = None
        LambdaSyntheticPortfolioSnapshot = None
        LambdaSyntheticPortfolioTimeSeries = None
        LambdaTransactionType = None


class ModelConverter:
    """
    Utility class for converting between local and Lambda domain models.
    """

    @staticmethod
    def local_to_lambda_transaction_type(local_type: Any) -> LambdaTransactionType:
        """Convert local TransactionType to Lambda TransactionType."""
        if LocalTransactionType is None:
            # If local models not available, assume it's already a string
            return LambdaTransactionType(str(local_type))

        return LambdaTransactionType(local_type.value)

    @staticmethod
    def lambda_to_local_transaction_type(lambda_type: LambdaTransactionType) -> Any:
        """Convert Lambda TransactionType to local TransactionType."""
        if LocalTransactionType is None:
            return lambda_type

        return LocalTransactionType(lambda_type.value)

    @staticmethod
    def local_to_lambda_position(local_position: Any) -> LambdaPosition:
        """Convert local Position to Lambda Position."""
        if LocalPosition is None:
            msg = "Local Position model not available"
            raise ValueError(msg)

        return LambdaPosition(
            ticker=local_position.ticker,
            shares=local_position.shares,
            avg_cost=local_position.avg_cost,
            total_invested=local_position.total_invested,
            current_price=local_position.current_price,
            trading_date=local_position.trading_date,
            realized_gains=local_position.realized_gains,
            realized_losses=local_position.realized_losses,
            unrealized_gains=local_position.unrealized_gains,
            unrealized_losses=local_position.unrealized_losses,
            daily_return=local_position.daily_return,
            cumulative_return=local_position.cumulative_return,
            portfolio_weight=local_position.portfolio_weight,
            benchmark_weight=local_position.benchmark_weight,
            active_return_contribution=local_position.active_return_contribution,
            active_risk_contribution=local_position.active_risk_contribution,
        )

    @staticmethod
    def lambda_to_local_position(lambda_position: LambdaPosition) -> Any:
        """Convert Lambda Position to local Position."""
        if LocalPosition is None:
            return lambda_position

        return LocalPosition(
            ticker=lambda_position.ticker,
            shares=lambda_position.shares,
            avg_cost=lambda_position.avg_cost,
            total_invested=lambda_position.total_invested,
            current_price=lambda_position.current_price,
            trading_date=lambda_position.trading_date,
            realized_gains=lambda_position.realized_gains,
            realized_losses=lambda_position.realized_losses,
            unrealized_gains=lambda_position.unrealized_gains,
            unrealized_losses=lambda_position.unrealized_losses,
            daily_return=lambda_position.daily_return,
            cumulative_return=lambda_position.cumulative_return,
            portfolio_weight=lambda_position.portfolio_weight,
            benchmark_weight=lambda_position.benchmark_weight,
            active_return_contribution=lambda_position.active_return_contribution,
            active_risk_contribution=lambda_position.active_risk_contribution,
        )

    @staticmethod
    def local_to_lambda_portfolio(local_portfolio: Any) -> LambdaPortfolio:
        """Convert local Portfolio to Lambda Portfolio."""
        if LocalPortfolio is None:
            msg = "Local Portfolio model not available"
            raise ValueError(msg)

        # Convert positions
        lambda_positions = {}
        for ticker, position in local_portfolio.positions.items():
            lambda_positions[ticker] = ModelConverter.local_to_lambda_position(position)

        return LambdaPortfolio(
            id=local_portfolio.id,
            user_id=local_portfolio.user_id,
            name=local_portfolio.name,
            description=local_portfolio.description,
            positions=lambda_positions,
            cash_balance=local_portfolio.cash_balance,
            benchmark_id=local_portfolio.benchmark_id,
            active_share=local_portfolio.active_share,
            tracking_error=local_portfolio.tracking_error,
            information_ratio=local_portfolio.information_ratio,
            trading_date=local_portfolio.trading_date,
            last_updated=local_portfolio.last_updated,
        )

    @staticmethod
    def lambda_to_local_portfolio(lambda_portfolio: LambdaPortfolio) -> Any:
        """Convert Lambda Portfolio to local Portfolio."""
        if LocalPortfolio is None:
            return lambda_portfolio

        # Convert positions
        local_positions = {}
        for ticker, position in lambda_portfolio.positions.items():
            local_positions[ticker] = ModelConverter.lambda_to_local_position(position)

        return LocalPortfolio(
            id=lambda_portfolio.id,
            user_id=lambda_portfolio.user_id,
            name=lambda_portfolio.name,
            description=lambda_portfolio.description,
            positions=local_positions,
            cash_balance=lambda_portfolio.cash_balance,
            benchmark_id=lambda_portfolio.benchmark_id,
            active_share=lambda_portfolio.active_share,
            tracking_error=lambda_portfolio.tracking_error,
            information_ratio=lambda_portfolio.information_ratio,
            trading_date=lambda_portfolio.trading_date,
            last_updated=lambda_portfolio.last_updated,
        )

    @staticmethod
    def local_to_lambda_buying_metrics(local_metrics: Any) -> LambdaBuyingMetrics:
        """Convert local BuyingMetrics to Lambda BuyingMetrics."""
        if LocalBuyingMetrics is None:
            msg = "Local BuyingMetrics model not available"
            raise ValueError(msg)

        return LambdaBuyingMetrics(
            avg_entry_timing_score=local_metrics.avg_entry_timing_score,
            price_execution_quality=local_metrics.price_execution_quality,
            entry_success_rate=local_metrics.entry_success_rate,
            avg_days_to_profitability=local_metrics.avg_days_to_profitability,
            timing_score_trend=local_metrics.timing_score_trend,
            execution_quality_trend=local_metrics.execution_quality_trend,
            success_rate_trend=local_metrics.success_rate_trend,
            total_entries=local_metrics.total_entries,
            profitable_entries=local_metrics.profitable_entries,
            avg_entry_slippage=local_metrics.avg_entry_slippage,
        )

    @staticmethod
    def local_to_lambda_sizing_metrics(local_metrics: Any) -> LambdaSizingMetrics:
        """Convert local SizingMetrics to Lambda SizingMetrics."""
        if LocalSizingMetrics is None:
            msg = "Local SizingMetrics model not available"
            raise ValueError(msg)

        return LambdaSizingMetrics(
            sizing_efficiency_score=local_metrics.sizing_efficiency_score,
            concentration_risk_score=local_metrics.concentration_risk_score,
            diversification_effectiveness=local_metrics.diversification_effectiveness,
            size_timing_correlation=local_metrics.size_timing_correlation,
            efficiency_trend=local_metrics.efficiency_trend,
            concentration_trend=local_metrics.concentration_trend,
            diversification_trend=local_metrics.diversification_trend,
            avg_position_size=local_metrics.avg_position_size,
            largest_position_size=local_metrics.largest_position_size,
            position_size_volatility=local_metrics.position_size_volatility,
            kelly_criterion_adherence=local_metrics.kelly_criterion_adherence,
        )

    @staticmethod
    def local_to_lambda_selling_metrics(local_metrics: Any) -> LambdaSellingMetrics:
        """Convert local SellingMetrics to Lambda SellingMetrics."""
        if LocalSellingMetrics is None:
            msg = "Local SellingMetrics model not available"
            raise ValueError(msg)

        return LambdaSellingMetrics(
            exit_timing_score=local_metrics.exit_timing_score,
            profit_realization_efficiency=local_metrics.profit_realization_efficiency,
            loss_cutting_effectiveness=local_metrics.loss_cutting_effectiveness,
            holding_period_optimization=local_metrics.holding_period_optimization,
            timing_score_trend=local_metrics.timing_score_trend,
            profit_realization_trend=local_metrics.profit_realization_trend,
            loss_cutting_trend=local_metrics.loss_cutting_trend,
            total_exits=local_metrics.total_exits,
            profitable_exits=local_metrics.profitable_exits,
            avg_holding_period=local_metrics.avg_holding_period,
            avg_exit_slippage=local_metrics.avg_exit_slippage,
            win_loss_ratio=local_metrics.win_loss_ratio,
        )

    @staticmethod
    def local_to_lambda_behavioral_attribution(
        local_attribution: Any,
    ) -> LambdaBehavioralAttribution:
        """Convert local BehavioralAttribution to Lambda BehavioralAttribution."""
        if LocalBehavioralAttribution is None:
            msg = "Local BehavioralAttribution model not available"
            raise ValueError(msg)

        return LambdaBehavioralAttribution(
            id=local_attribution.id,
            portfolio_id=local_attribution.portfolio_id,
            analysis_date=local_attribution.analysis_date,
            analysis_period=local_attribution.analysis_period,
            buying_performance=ModelConverter.local_to_lambda_buying_metrics(
                local_attribution.buying_performance
            ),
            sizing_performance=ModelConverter.local_to_lambda_sizing_metrics(
                local_attribution.sizing_performance
            ),
            selling_performance=ModelConverter.local_to_lambda_selling_metrics(
                local_attribution.selling_performance
            ),
            overall_skill_score=local_attribution.overall_skill_score,
            dominant_behavior=local_attribution.dominant_behavior,
            skill_trend=local_attribution.skill_trend,
            buying_attribution=local_attribution.buying_attribution,
            sizing_attribution=local_attribution.sizing_attribution,
            selling_attribution=local_attribution.selling_attribution,
        )

    @staticmethod
    def local_to_lambda_synthetic_portfolio(
        local_synthetic: Any,
    ) -> LambdaSyntheticPortfolio:
        """Convert local SyntheticPortfolio to Lambda SyntheticPortfolio."""
        if LocalSyntheticPortfolio is None:
            msg = "Local SyntheticPortfolio model not available"
            raise ValueError(msg)

        return LambdaSyntheticPortfolio(
            id=local_synthetic.id,
            name=local_synthetic.name,
            user_id=local_synthetic.user_id,
            creation_method=local_synthetic.creation_method,
            target_allocations=local_synthetic.target_allocations,
            rebalance_frequency=local_synthetic.rebalance_frequency,
            last_rebalance_date=local_synthetic.last_rebalance_date,
            base_portfolio_value=local_synthetic.base_portfolio_value,
            description=local_synthetic.description,
            strategy_rationale=local_synthetic.strategy_rationale,
            created_date=local_synthetic.created_date,
            last_updated=local_synthetic.last_updated,
        )

    @staticmethod
    def create_lambda_models_from_dynamodb(
        dynamodb_items: list[dict[str, Any]], model_type: str
    ) -> list[Any]:
        """
        Create Lambda models from DynamoDB items.

        Args:
            dynamodb_items: List of DynamoDB items
            model_type: Type of model to create ('portfolio', 'behavioral_attribution', etc.)

        Returns:
            List of Lambda model instances
        """
        models = []

        for item in dynamodb_items:
            if model_type == "portfolio":
                model = LambdaPortfolio.from_dynamodb_item(item)
            elif model_type == "behavioral_attribution":
                model = LambdaBehavioralAttribution.from_dynamodb_item(item)
            elif model_type == "synthetic_portfolio":
                model = LambdaSyntheticPortfolio.from_dynamodb_item(item)
            elif model_type == "position":
                model = LambdaPosition.from_dynamodb_item(item)
            else:
                msg = f"Unknown model type: {model_type}"
                raise ValueError(msg)

            models.append(model)

        return models

    @staticmethod
    def prepare_lambda_models_for_dynamodb(
        lambda_models: list[Any],
    ) -> list[dict[str, Any]]:
        """
        Prepare Lambda models for DynamoDB storage.

        Args:
            lambda_models: List of Lambda model instances

        Returns:
            List of DynamoDB-ready dictionaries
        """
        dynamodb_items = []

        for model in lambda_models:
            if hasattr(model, "to_dynamodb_item"):
                item = model.to_dynamodb_item()
                dynamodb_items.append(item)
            else:
                msg = f"Model {type(model)} does not support DynamoDB serialization"
                raise ValueError(msg)

        return dynamodb_items

    @staticmethod
    def convert_batch_local_to_lambda(
        local_models: list[Any], model_type: str
    ) -> list[Any]:
        """
        Convert a batch of local models to Lambda models.

        Args:
            local_models: List of local model instances
            model_type: Type of models being converted

        Returns:
            List of Lambda model instances
        """
        lambda_models = []

        for local_model in local_models:
            if model_type == "portfolio":
                lambda_model = ModelConverter.local_to_lambda_portfolio(local_model)
            elif model_type == "behavioral_attribution":
                lambda_model = ModelConverter.local_to_lambda_behavioral_attribution(
                    local_model
                )
            elif model_type == "synthetic_portfolio":
                lambda_model = ModelConverter.local_to_lambda_synthetic_portfolio(
                    local_model
                )
            elif model_type == "position":
                lambda_model = ModelConverter.local_to_lambda_position(local_model)
            else:
                msg = f"Unknown model type: {model_type}"
                raise ValueError(msg)

            lambda_models.append(lambda_model)

        return lambda_models

    @staticmethod
    def extract_model_summary(lambda_model: Any) -> dict[str, Any]:
        """
        Extract a summary of key fields from a Lambda model.

        Args:
            lambda_model: Lambda model instance

        Returns:
            Dictionary with key model fields
        """
        if isinstance(lambda_model, LambdaPortfolio):
            return {
                "id": lambda_model.id,
                "user_id": lambda_model.user_id,
                "name": lambda_model.name,
                "total_market_value": lambda_model.total_market_value,
                "active_share": lambda_model.active_share,
                "trading_date": lambda_model.trading_date.isoformat(),
                "position_count": len(lambda_model.positions),
            }
        if isinstance(lambda_model, LambdaBehavioralAttribution):
            return {
                "id": lambda_model.id,
                "portfolio_id": lambda_model.portfolio_id,
                "analysis_date": lambda_model.analysis_date.isoformat(),
                "overall_skill_score": lambda_model.overall_skill_score,
                "dominant_behavior": lambda_model.dominant_behavior,
                "total_attribution": lambda_model.total_attribution,
            }
        if isinstance(lambda_model, LambdaSyntheticPortfolio):
            return {
                "id": lambda_model.id,
                "name": lambda_model.name,
                "user_id": lambda_model.user_id,
                "creation_method": lambda_model.creation_method,
                "total_allocation": lambda_model.total_allocation,
                "number_of_assets": lambda_model.number_of_assets,
            }
        return {
            "type": type(lambda_model).__name__,
            "id": getattr(lambda_model, "id", "unknown"),
        }


# Factory functions for creating Lambda models
def create_lambda_portfolio_from_dict(data: dict[str, Any]) -> LambdaPortfolio:
    """Create Lambda Portfolio from dictionary data."""
    return LambdaPortfolio(**data)


def create_lambda_behavioral_attribution_from_dict(
    data: dict[str, Any],
) -> LambdaBehavioralAttribution:
    """Create Lambda BehavioralAttribution from dictionary data."""
    # Convert nested metrics
    if "buying_performance" in data and isinstance(data["buying_performance"], dict):
        data["buying_performance"] = LambdaBuyingMetrics(**data["buying_performance"])

    if "sizing_performance" in data and isinstance(data["sizing_performance"], dict):
        data["sizing_performance"] = LambdaSizingMetrics(**data["sizing_performance"])

    if "selling_performance" in data and isinstance(data["selling_performance"], dict):
        data["selling_performance"] = LambdaSellingMetrics(
            **data["selling_performance"]
        )

    return LambdaBehavioralAttribution(**data)


def create_lambda_synthetic_portfolio_from_dict(
    data: dict[str, Any],
) -> LambdaSyntheticPortfolio:
    """Create Lambda SyntheticPortfolio from dictionary data."""
    return LambdaSyntheticPortfolio(**data)
