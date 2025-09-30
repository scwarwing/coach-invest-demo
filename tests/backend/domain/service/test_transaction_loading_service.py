import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from backend.domain.services.transaction_loading_service import (
    InvalidTransactionDataError,
    InvalidTransactionPriceError,
    MissingMarketDataError,
    TransactionLoadingError,
    TransactionLoadingService,
    TransactionReformatter,
)
from backend.domain.value_objects.enums import TransactionType


class TestTransactionReformatter:
    def test_fix_transaction_type_valid(self) -> None:
        tx = {"type": "Buy"}
        result = TransactionReformatter.fix_transaction_type(tx.copy())
        assert result["type"] == "buy"

    def test_fix_transaction_type_invalid(self) -> None:
        tx = {"type": "INVALID"}
        with pytest.raises(InvalidTransactionDataError):
            TransactionReformatter.fix_transaction_type(tx.copy())

    def test_fix_timestamp_iso(self) -> None:
        tx = {"timestamp": "2024-01-15T10:00:00Z"}
        result = TransactionReformatter.fix_timestamp(tx.copy())
        assert isinstance(result["timestamp"], datetime)
        assert result["timestamp"].year == 2024

    def test_fix_timestamp_invalid(self) -> None:
        tx = {"timestamp": "not-a-date"}
        with pytest.raises(InvalidTransactionDataError):
            TransactionReformatter.fix_timestamp(tx.copy())

    def test_fix_numeric_fields_valid(self) -> None:
        tx = {"shares": "100", "price": "150.5"}
        result = TransactionReformatter.fix_numeric_fields(tx.copy())
        assert result["shares"] == 100.0
        assert result["price"] == 150.5

    def test_fix_numeric_fields_invalid(self) -> None:
        tx = {"shares": "abc"}
        with pytest.raises(InvalidTransactionDataError):
            TransactionReformatter.fix_numeric_fields(tx.copy())

    def test_add_missing_fields(self) -> None:
        tx = {}
        result = TransactionReformatter.add_missing_fields(
            tx.copy(), "user1", "portfolio1"
        )
        assert result["user_id"] == "user1"
        assert result["portfolio_id"] == "portfolio1"
        assert "id" in result
        assert result["notes"] is None
        assert isinstance(result["timestamp"], datetime)


class TestTransactionLoadingService:
    @pytest.fixture
    def service(self, tmp_path) -> TransactionLoadingService:
        return TransactionLoadingService(data_dir=str(tmp_path))

    @pytest.fixture
    def sample_transactions(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "buy",
                "ticker": "AAPL",
                "shares": 100.0,
                "price": 150.5,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            },
            {
                "type": "sell",
                "ticker": "GOOGL",
                "shares": 50.0,
                "price": 2500.0,
                "timestamp": datetime(2024, 2, 15, tzinfo=UTC),
            },
            {
                "type": "cash_in",
                "ticker": "",
                "shares": 1.0,
                "price": 1000.0,
                "timestamp": datetime(2024, 3, 1, tzinfo=UTC),
            },
        ]

    @patch(
        "backend.domain.services.transaction_loading_service.MarketDataService.update_market_data"
    )
    @patch.object(TransactionLoadingService, "_validate_price_against_market_data")
    def test_load_transactions_success(
        self, mock_validate_price, mock_update, service, sample_transactions
    ) -> None:
        mock_update.return_value = None
        mock_validate_price.return_value = None  # Mock to avoid file system access
        transactions = service.load_transactions(
            sample_transactions, "user1", "portfolio1"
        )
        assert len(transactions) == 3
        assert transactions[0].ticker == "AAPL"
        assert transactions[1].ticker == "GOOGL"
        assert transactions[2].type == TransactionType.CASH_IN

    @patch(
        "backend.domain.services.transaction_loading_service.MarketDataService.update_market_data"
    )
    @patch.object(TransactionLoadingService, "_validate_price_against_market_data")
    def test_load_transactions_market_data_creation(
        self, mock_validate_price, mock_update, service
    ) -> None:
        mock_update.return_value = None
        mock_validate_price.return_value = None  # Mock to avoid file system access
        txs = [
            {
                "type": "buy",
                "ticker": "NEWSTOCK",
                "shares": 10.0,
                "price": 50.0,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            }
        ]
        transactions = service.load_transactions(txs, "user1", "portfolio1")
        mock_update.assert_called_once_with("NEWSTOCK")
        assert len(transactions) == 1

    @patch(
        "backend.domain.services.transaction_loading_service.MarketDataService.update_market_data"
    )
    def test_load_transactions_market_data_error(self, mock_update, service) -> None:
        mock_update.side_effect = Exception("API Error")
        txs = [
            {
                "type": "buy",
                "ticker": "AAPL",
                "shares": 10.0,
                "price": 150.0,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            }
        ]
        with pytest.raises(
            TransactionLoadingError, match="Market data creation failed"
        ):
            service.load_transactions(txs, "user1", "portfolio1")

    @patch.object(TransactionLoadingService, "_validate_price_against_market_data")
    def test_validate_transaction_batch_success(
        self, mock_validate_price, service, sample_transactions
    ) -> None:
        mock_validate_price.return_value = None  # Mock to avoid file system access
        result = service.validate_transaction_batch(
            sample_transactions, "user1", "portfolio1"
        )
        assert result["valid"] is True
        assert len(result["transactions"]) == 3
        assert result["errors"] == []

    def test_validate_transaction_batch_error(self, service) -> None:
        txs = [{"type": "invalid", "ticker": "AAPL", "shares": 10.0, "price": 150.0}]
        result = service.validate_transaction_batch(txs, "user1", "portfolio1")
        assert result["valid"] is False
        assert any("Transaction validation failed" in err for err in result["errors"])

    def test_get_supported_transaction_types(self, service) -> None:
        types = service.get_supported_transaction_types()
        assert TransactionType.BUY in types
        assert TransactionType.SELL in types
        assert TransactionType.CASH_IN in types
        assert TransactionType.CASH_OUT in types

    @patch(
        "backend.domain.services.transaction_loading_service.MarketDataService.update_market_data"
    )
    def test_no_market_data_for_cash(self, mock_update, service) -> None:
        mock_update.return_value = None
        txs = [
            {
                "type": "cash_in",
                "ticker": "",
                "shares": 1.0,
                "price": 1000.0,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            }
        ]
        transactions = service.load_transactions(txs, "user1", "portfolio1")
        mock_update.assert_not_called()
        assert len(transactions) == 1
        assert transactions[0].type == TransactionType.CASH_IN

    def test_reformat_transaction(self, service) -> None:
        tx = {
            "type": "Buy",
            "ticker": "AAPL",
            "shares": "100",
            "price": 150.5,
            "timestamp": "2024-01-15",
        }
        result = service._reformat_transaction(tx, "user1", "portfolio1")
        assert result["type"] == "buy"
        assert result["shares"] == 100.0
        assert isinstance(result["timestamp"], datetime)
        assert result["user_id"] == "user1"
        assert result["portfolio_id"] == "portfolio1"

    def test_ticker_exists_true(self, service, monkeypatch) -> None:
        # Patch Path.exists to avoid touching filesystem

        monkeypatch.setattr(Path, "exists", lambda self: True)
        assert service._ticker_exists("AAPL") is True

    def test_ticker_exists_false(self, service, monkeypatch) -> None:
        monkeypatch.setattr(Path, "exists", lambda self: False)
        assert service._ticker_exists("FAKE") is False

    def test_create_market_data_success(self, service) -> None:
        with patch(
            "backend.domain.services.transaction_loading_service.MarketDataService.update_market_data"
        ) as mock_update:
            mock_update.return_value = None
            service._create_market_data("AAPL")
            mock_update.assert_called_once_with("AAPL")

    def test_create_market_data_failure(self, service) -> None:
        with patch(
            "backend.domain.services.transaction_loading_service.MarketDataService.update_market_data"
        ) as mock_update:
            mock_update.side_effect = Exception("API Error")
            with pytest.raises(
                MissingMarketDataError, match="Failed to create market data"
            ):
                service._create_market_data("AAPL")

    def test_validate_single_transaction_success(self, service) -> None:
        tx = {
            "id": str(uuid.uuid4()),
            "user_id": "user1",
            "portfolio_id": "portfolio1",
            "type": TransactionType.BUY,
            "ticker": "AAPL",
            "shares": 100.0,
            "price": 150.5,
            "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
        }
        transaction = service._validate_single_transaction(tx)
        assert transaction.ticker == "AAPL"
        assert transaction.shares == 100.0

    def test_validate_single_transaction_failure(self, service) -> None:
        tx = {
            "type": "buy",
            "ticker": "AAPL",
            "shares": -50.0,
            "price": 150.5,
        }
        with pytest.raises(InvalidTransactionDataError):
            service._validate_single_transaction(tx)

    def test_add_missing_fields_in_reformatter(self) -> None:
        tx = {"type": "buy", "ticker": "AAPL"}
        result = TransactionReformatter.add_missing_fields(tx, "user1", "portfolio1")
        assert result["user_id"] == "user1"
        assert result["portfolio_id"] == "portfolio1"
        assert "id" in result
        assert result["notes"] is None
        assert isinstance(result["timestamp"], datetime)

    def test_fix_numeric_fields_in_reformatter(self) -> None:
        tx = {"shares": "100", "price": "150.5"}
        result = TransactionReformatter.fix_numeric_fields(tx)
        assert result["shares"] == 100.0
        assert result["price"] == 150.5

    def test_fix_transaction_type_in_reformatter(self) -> None:
        tx = {"type": "Buy"}
        result = TransactionReformatter.fix_transaction_type(tx)
        assert result["type"] == "buy"

    def test_fix_timestamp_in_reformatter(self) -> None:
        tx = {"timestamp": "2024-01-15T10:00:00Z"}
        result = TransactionReformatter.fix_timestamp(tx)
        assert isinstance(result["timestamp"], datetime)
        assert result["timestamp"].year == 2024

    def test_fix_timestamp_invalid_in_reformatter(self) -> None:
        tx = {"timestamp": "not-a-date"}
        with pytest.raises(InvalidTransactionDataError):
            TransactionReformatter.fix_timestamp(tx)

    def test_fix_numeric_fields_invalid_in_reformatter(self) -> None:
        tx = {"shares": "abc"}
        with pytest.raises(InvalidTransactionDataError):
            TransactionReformatter.fix_numeric_fields(tx)

    def test_validate_transaction_batch_with_errors(self, service) -> None:
        txs = [{"type": "invalid", "ticker": "AAPL", "shares": 10.0, "price": 150.0}]
        result = service.validate_transaction_batch(txs, "user1", "portfolio1")
        assert result["valid"] is False
        assert any("Transaction validation failed" in err for err in result["errors"])

    def test_load_transactions_auto_reformat_disabled(self, service) -> None:
        # Without auto_reformat, validation collects errors and raises TransactionLoadingError
        txs = [
            {
                "type": "Buy",
                "ticker": "AAPL",
                "shares": "100",
                "price": 150.5,
                "timestamp": "2024-01-15",
            }
        ]
        with pytest.raises(TransactionLoadingError):
            service.load_transactions(txs, "user1", "portfolio1", auto_reformat=False)

    @patch.object(TransactionLoadingService, "_validate_price_against_market_data")
    def test_load_transactions_create_market_data_disabled(
        self, mock_validate_price, service
    ) -> None:
        # Should not call market data creation if disabled
        mock_validate_price.return_value = None  # Mock to avoid file system access
        with patch(
            "backend.domain.services.transaction_loading_service.MarketDataService.update_market_data"
        ) as mock_update:
            txs = [
                {
                    "type": "buy",
                    "ticker": "NEWSTOCK",
                    "shares": 10.0,
                    "price": 50.0,
                    "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
                }
            ]
            service.load_transactions(
                txs, "user1", "portfolio1", create_market_data=False
            )
            mock_update.assert_not_called()

    @patch("pathlib.Path.open")
    @patch("json.load")
    def test_get_daily_high_low_success(
        self, mock_json_load, mock_path_open, service
    ) -> None:
        """Test successful retrieval of daily high/low prices."""
        # Mock the file operations
        mock_json_load.return_value = {
            "2024-01-15": {
                "high": 155.0,
                "low": 145.0,
                "close": 150.0,
                "open": 148.0,
                "volume": 1000000,
            }
        }

        tx_date = datetime(2024, 1, 15, tzinfo=UTC)
        high, low = service._get_daily_high_low("AAPL", tx_date)

        assert high == 155.0
        assert low == 145.0
        mock_path_open.assert_called_once()
        mock_json_load.assert_called_once()

    @patch("pathlib.Path.open")
    def test_get_daily_high_low_file_not_found(self, mock_path_open, service) -> None:
        """Test handling of missing market data file."""
        # Mock FileNotFoundError
        mock_path_open.side_effect = FileNotFoundError("File not found")

        tx_date = datetime(2024, 1, 15, tzinfo=UTC)

        with pytest.raises(MissingMarketDataError, match="Market data file not found"):
            service._get_daily_high_low("NONEXISTENT", tx_date)

    @patch("pathlib.Path.open")
    @patch("json.load")
    def test_get_daily_high_low_date_not_found(
        self, mock_json_load, mock_path_open, service
    ) -> None:
        """Test handling of missing date in market data."""
        # Mock market data without the requested date
        mock_json_load.return_value = {
            "2024-01-14": {"high": 155.0, "low": 145.0, "close": 150.0}
        }

        tx_date = datetime(2024, 1, 15, tzinfo=UTC)  # Date not in data

        with pytest.raises(
            MissingMarketDataError, match="No market data for AAPL on 2024-01-15"
        ):
            service._get_daily_high_low("AAPL", tx_date)

    @patch("pathlib.Path.open")
    @patch("json.load")
    def test_get_daily_high_low_malformed_data(
        self, mock_json_load, mock_path_open, service
    ) -> None:
        """Test handling of malformed market data."""
        # Mock market data with missing high/low
        mock_json_load.return_value = {
            "2024-01-15": {
                "close": 150.0,
                "open": 148.0,
                # Missing high and low
            }
        }

        tx_date = datetime(2024, 1, 15, tzinfo=UTC)

        with pytest.raises(MissingMarketDataError, match="Malformed market data"):
            service._get_daily_high_low("AAPL", tx_date)

    @patch("pathlib.Path.open")
    @patch("json.load")
    def test_get_daily_high_low_invalid_values(
        self, mock_json_load, mock_path_open, service
    ) -> None:
        """Test handling of invalid high/low values."""
        # Mock market data with non-numeric values
        mock_json_load.return_value = {
            "2024-01-15": {"high": "invalid", "low": 145.0, "close": 150.0}
        }

        tx_date = datetime(2024, 1, 15, tzinfo=UTC)

        with pytest.raises(MissingMarketDataError, match="Malformed market data"):
            service._get_daily_high_low("AAPL", tx_date)

    @patch.object(TransactionLoadingService, "_get_daily_high_low")
    def test_validate_price_against_market_data_buy_valid(
        self, mock_get_high_low, service
    ) -> None:
        """Test validation of valid BUY transaction price within range."""
        # Mock the high/low return
        mock_get_high_low.return_value = (155.0, 145.0)

        # Create transaction with price within range
        transaction = type(
            "Transaction",
            (),
            {
                "type": TransactionType.BUY,
                "ticker": "AAPL",
                "price": 150.0,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            },
        )()

        # Should not raise any exception
        service._validate_price_against_market_data(transaction)
        mock_get_high_low.assert_called_once_with("AAPL", transaction.timestamp)

    @patch.object(TransactionLoadingService, "_get_daily_high_low")
    def test_validate_price_against_market_data_sell_valid(
        self, mock_get_high_low, service
    ) -> None:
        """Test validation of valid SELL transaction price within range."""
        # Mock the high/low return
        mock_get_high_low.return_value = (155.0, 145.0)

        # Create transaction with price within range
        transaction = type(
            "Transaction",
            (),
            {
                "type": TransactionType.SELL,
                "ticker": "AAPL",
                "price": 152.0,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            },
        )()

        # Should not raise any exception
        service._validate_price_against_market_data(transaction)
        mock_get_high_low.assert_called_once_with("AAPL", transaction.timestamp)

    @patch.object(TransactionLoadingService, "_get_daily_high_low")
    def test_validate_price_against_market_data_buy_too_high(
        self, mock_get_high_low, service
    ) -> None:
        """Test validation of BUY transaction with price above high."""
        # Mock the high/low return
        mock_get_high_low.return_value = (155.0, 145.0)

        # Create transaction with price above high
        transaction = type(
            "Transaction",
            (),
            {
                "type": TransactionType.BUY,
                "ticker": "AAPL",
                "price": 160.0,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            },
        )()

        with pytest.raises(InvalidTransactionPriceError) as exc_info:
            service._validate_price_against_market_data(transaction)

        assert "Invalid transaction price" in str(exc_info.value)
        assert "price 160.0 outside range [145.0, 155.0]" in str(exc_info.value)

    @patch.object(TransactionLoadingService, "_get_daily_high_low")
    def test_validate_price_against_market_data_sell_too_low(
        self, mock_get_high_low, service
    ) -> None:
        """Test validation of SELL transaction with price below low."""
        # Mock the high/low return
        mock_get_high_low.return_value = (155.0, 145.0)

        # Create transaction with price below low
        transaction = type(
            "Transaction",
            (),
            {
                "type": TransactionType.SELL,
                "ticker": "AAPL",
                "price": 140.0,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            },
        )()

        with pytest.raises(InvalidTransactionPriceError) as exc_info:
            service._validate_price_against_market_data(transaction)

        assert "Invalid transaction price" in str(exc_info.value)
        assert "price 140.0 outside range [145.0, 155.0]" in str(exc_info.value)

    def test_validate_price_against_market_data_cash_transaction(self, service) -> None:
        """Test that cash transactions are not validated against market data."""
        # Create cash transaction (no ticker validation needed)
        transaction = type(
            "Transaction",
            (),
            {
                "type": TransactionType.CASH_IN,
                "ticker": "",
                "price": 1000.0,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            },
        )()

        # Should not raise any exception and should not attempt to read market data
        service._validate_price_against_market_data(transaction)

    @patch.object(TransactionLoadingService, "_get_daily_high_low")
    def test_validate_price_against_market_data_missing_market_data(
        self, mock_get_high_low, service
    ) -> None:
        """Test validation when market data is missing."""
        # Mock _get_daily_high_low to raise MissingMarketDataError
        mock_get_high_low.side_effect = MissingMarketDataError(
            "Market data file not found"
        )

        # Create transaction
        transaction = type(
            "Transaction",
            (),
            {
                "type": TransactionType.BUY,
                "ticker": "MISSING",
                "price": 150.0,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            },
        )()

        with pytest.raises(MissingMarketDataError, match="Market data file not found"):
            service._validate_price_against_market_data(transaction)

    @patch.object(TransactionLoadingService, "_get_daily_high_low")
    def test_validate_price_against_market_data_boundary_values(
        self, mock_get_high_low, service
    ) -> None:
        """Test validation at boundary values (exactly at high/low)."""
        # Mock the high/low return
        mock_get_high_low.return_value = (155.0, 145.0)

        # Test at exact low
        transaction_low = type(
            "Transaction",
            (),
            {
                "type": TransactionType.BUY,
                "ticker": "AAPL",
                "price": 145.0,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            },
        )()
        service._validate_price_against_market_data(transaction_low)

        # Test at exact high
        transaction_high = type(
            "Transaction",
            (),
            {
                "type": TransactionType.SELL,
                "ticker": "AAPL",
                "price": 155.0,
                "timestamp": datetime(2024, 1, 15, tzinfo=UTC),
            },
        )()
        service._validate_price_against_market_data(transaction_high)
