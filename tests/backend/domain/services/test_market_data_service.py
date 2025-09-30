from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from backend.domain.services.market_data_service import MarketDataService


@pytest.fixture
def sample_df() -> pd.DataFrame:
    idx = pd.to_datetime(["2024-01-01", "2024-01-02"])
    return pd.DataFrame(
        {
            "Open": [100, 101],
            "Close": [102, 103],
            "Volume": [1000, 1100],
            "Dividend": [0.0, 0.5],
        },
        index=idx,
    )


@patch("yfinance.Ticker")
def test_fetch_daily_adjusted(mock_ticker: MagicMock, sample_df: pd.DataFrame) -> None:
    mock_instance = MagicMock()
    mock_instance.history.return_value = sample_df
    mock_ticker.return_value = mock_instance

    result = MarketDataService.fetch_daily_adjusted("AAPL", "2024-01-01", "2024-01-03")
    assert "2024-01-01" in result
    assert "2024-01-02" in result
    assert result["2024-01-02"]["dividend"] == 0.5
