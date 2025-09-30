import React, { useState, useEffect, useMemo } from 'react';
import { LineChart, Line, XAxis, YAxis, ResponsiveContainer, Tooltip } from 'recharts';
import styled from 'styled-components';

import { DEFAULT_END_DATE } from '../constants';
import { useTimeContext, TimePeriod } from '../context/TimeContext';
import { getHistoricalMarketData, getCurrentPrices } from '../services/marketDataService';
import { theme } from '../theme';

import { Card } from './Card';

// Helper function to get company names
const getCompanyName = (ticker: string): string => {
  const companyNames: Record<string, string> = {
    AAPL: 'Apple Inc.',
    MSFT: 'Microsoft Corporation',
    GOOGL: 'Alphabet Inc.',
    AMZN: 'Amazon.com Inc.',
    TSLA: 'Tesla, Inc.',
    NVDA: 'NVIDIA Corporation',
    META: 'Meta Platforms Inc.',
    GS: 'Goldman Sachs Group Inc.',
    JPM: 'JPMorgan Chase & Co.',
    V: 'Visa Inc.',
    MA: 'Mastercard Inc.',
    UNH: 'UnitedHealth Group Inc.',
    HD: 'Home Depot Inc.',
    PG: 'Procter & Gamble Co.',
    JNJ: 'Johnson & Johnson',
  };
  return companyNames[ticker] || `${ticker} Corp.`;
};

interface StockChartProps {
  symbol: string;
  height?: number;
  showDetails?: boolean;
  showTimeSelector?: boolean;
  showTickerOnly?: boolean; // Show only ticker symbol, no company name or price
  onTimeframeChange?: (timeframe: string) => void;
}

const ChartContainer = styled.div<{ height: number }>`
  width: 100%;
  height: ${({ height }) => height}px;
  position: relative;
`;

const StockHeader = styled.div`
  display: flex;
  justify-content: between;
  align-items: flex-start;
  margin-bottom: ${theme.spacing.lg};
  gap: ${theme.spacing.lg};
`;

const StockInfoContainer = styled.div`
  flex: 1;
`;

const StockSymbol = styled.h2`
  font-size: ${theme.typography.sizes['2xl']};
  font-weight: ${theme.typography.weights.bold};
  color: ${theme.colors.textPrimary};
  margin-bottom: ${theme.spacing.xs};
`;

const StockName = styled.p`
  font-size: ${theme.typography.sizes.base};
  color: ${theme.colors.textSecondary};
  margin-bottom: ${theme.spacing.md};
`;

const PriceContainer = styled.div`
  display: flex;
  align-items: baseline;
  gap: ${theme.spacing.md};
  margin-bottom: ${theme.spacing.sm};
`;

const CurrentPrice = styled.span`
  font-size: ${theme.typography.sizes['3xl']};
  font-weight: ${theme.typography.weights.bold};
  color: ${theme.colors.textPrimary};
`;

const PriceChange = styled.span<{ isPositive: boolean }>`
  font-size: ${theme.typography.sizes.lg};
  font-weight: ${theme.typography.weights.medium};
  color: ${({ isPositive }) => (isPositive ? theme.colors.gain : theme.colors.loss)};
`;

const LoadingContainer = styled.div`
  display: flex;
  align-items: center;
  justify-content: center;
  height: 200px;
  color: ${theme.colors.textSecondary};
`;

const ErrorContainer = styled.div`
  display: flex;
  align-items: center;
  justify-content: center;
  height: 200px;
  color: ${theme.colors.error};
  text-align: center;
`;

const TimeframeButtons = styled.div`
  display: flex;
  gap: ${theme.spacing.sm};
  margin-bottom: ${theme.spacing.lg};
`;

const TimeframeButton = styled.button<{ active: boolean }>`
  padding: ${theme.spacing.sm} ${theme.spacing.md};
  border-radius: ${theme.borderRadius.md};
  font-size: ${theme.typography.sizes.sm};
  font-weight: ${theme.typography.weights.medium};
  border: 1px solid ${theme.colors.border};
  background-color: ${({ active }) => (active ? theme.colors.primary : 'transparent')};
  color: ${({ active }) => (active ? theme.colors.background : theme.colors.textSecondary)};
  transition: all 0.2s ease;
  cursor: pointer;

  &:hover {
    background-color: ${({ active }) =>
      active ? theme.colors.primaryDark : theme.colors.backgroundTertiary};
    color: ${({ active }) => (active ? theme.colors.background : theme.colors.textPrimary)};
  }
`;

// Types for chart components
interface StockTooltipPayload {
  payload: {
    date: string;
    price: number;
  };
}

interface StockTooltipProps {
  active?: boolean;
  payload?: StockTooltipPayload[];
  label?: string;
}

// Custom tooltip component
const CustomTooltip = ({ active, payload, label }: StockTooltipProps) => {
  if (active && payload && payload.length) {
    const data = payload[0].payload;
    return (
      <div
        style={{
          backgroundColor: theme.colors.backgroundTertiary,
          border: `1px solid ${theme.colors.border}`,
          borderRadius: theme.borderRadius.md,
          padding: theme.spacing.md,
          fontSize: theme.typography.sizes.sm,
        }}
      >
        <p style={{ color: theme.colors.textSecondary, marginBottom: theme.spacing.xs }}>
          {label ? new Date(label).toLocaleDateString() : 'No date'}
        </p>
        <p style={{ color: theme.colors.textPrimary, fontWeight: theme.typography.weights.medium }}>
          ${data.price?.toFixed(2)}
        </p>
      </div>
    );
  }
  return null;
};

interface StockData {
  symbol: string;
  name: string;
  currentPrice: number;
  change: number;
  changePercent: number;
}

interface HistoricalPoint {
  date: string;
  price: number;
}

export const StockChart: React.FC<StockChartProps> = ({
  symbol,
  height = 300,
  showDetails = true,
  showTimeSelector = true,
  showTickerOnly = false,
  onTimeframeChange,
}) => {
  const [stockData, setStockData] = useState<StockData | null>(null);
  const [historicalData, setHistoricalData] = useState<HistoricalPoint[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Use shared time context so all charts sync
  const { selectedPeriod, setSelectedPeriod } = useTimeContext();

  const timeframes = useMemo(
    () => [
      { label: '3Y', period: '3Y', days: 365 * 3 },
      { label: '1Y', period: '1Y', days: 365 },
      { label: '1M', period: '1M', days: 30 },
      { label: '1W', period: '1W', days: 7 },
    ],
    []
  );

  useEffect(() => {
    const fetchStockData = async () => {
      try {
        setLoading(true);
        setError(null);

        // Calculate date range based on selected timeframe
        const endDate = new Date(DEFAULT_END_DATE);
        const startDate = new Date();
        const selectedTf = timeframes.find(tf => tf.period === selectedPeriod);

        {
          const days = selectedTf?.days || 30;
          startDate.setTime(endDate.getTime());
          startDate.setDate(endDate.getDate() - days);
        }

        const startDateStr = startDate.toISOString().split('T')[0];
        const endDateStr = endDate.toISOString().split('T')[0];

        // Fetch current price and historical data
        const [currentPrices, historical] = await Promise.all([
          getCurrentPrices([symbol]),
          getHistoricalMarketData(symbol, startDateStr, endDateStr),
        ]);

        const currentPrice = currentPrices[symbol] || 0;

        // Calculate change from historical data
        let change = 0;
        let changePercent = 0;

        if (historical.length > 1) {
          const firstPrice = historical[0].price;
          const lastPrice = historical[historical.length - 1].price;
          change = lastPrice - firstPrice;
          changePercent = firstPrice > 0 ? (change / firstPrice) * 100 : 0;
        }

        setStockData({
          symbol,
          name: getCompanyName(symbol),
          currentPrice,
          change,
          changePercent,
        });

        setHistoricalData(historical);
      } catch (err) {
        setError(`Failed to load data for ${symbol}`);
        console.error('Error fetching stock data:', err);
      } finally {
        setLoading(false);
      }
    };

    fetchStockData();
  }, [symbol, selectedPeriod, timeframes]);

  const getPriceChange = () => {
    if (stockData) {
      return {
        change: stockData.change,
        changePercent: stockData.changePercent,
      };
    }
    return { change: 0, changePercent: 0 };
  };

  if (loading) {
    return (
      <Card>
        <LoadingContainer>
          <div className='animate-pulse'>Loading {symbol} data...</div>
        </LoadingContainer>
      </Card>
    );
  }

  if (error) {
    return (
      <Card>
        <ErrorContainer>
          <div>
            <p>{error}</p>
            <p style={{ fontSize: theme.typography.sizes.sm, marginTop: theme.spacing.sm }}>
              Please try again later
            </p>
          </div>
        </ErrorContainer>
      </Card>
    );
  }

  const { change, changePercent } = getPriceChange();
  const isPositive = change >= 0;

  return (
    <Card>
      {showDetails && stockData && (
        <StockHeader>
          <StockInfoContainer>
            <StockSymbol>{stockData.symbol}</StockSymbol>
            {!showTickerOnly && (
              <>
                <StockName>{stockData.name}</StockName>
                <PriceContainer>
                  <CurrentPrice>${stockData.currentPrice.toFixed(2)}</CurrentPrice>
                  <PriceChange isPositive={isPositive}>
                    {isPositive ? '+' : ''}${change.toFixed(2)} ({isPositive ? '+' : ''}
                    {changePercent.toFixed(2)}%)
                  </PriceChange>
                </PriceContainer>
              </>
            )}
          </StockInfoContainer>
        </StockHeader>
      )}

      {showTimeSelector && (
        <TimeframeButtons>
          {timeframes.map(tf => (
            <TimeframeButton
              key={tf.label}
              active={selectedPeriod === tf.period}
              onClick={() => {
                setSelectedPeriod(tf.period as TimePeriod);
                onTimeframeChange?.(tf.label);
              }}
            >
              {tf.label}
            </TimeframeButton>
          ))}
        </TimeframeButtons>
      )}

      <ChartContainer height={height}>
        <ResponsiveContainer width='100%' height='100%'>
          <LineChart data={historicalData} margin={{ top: 5, right: 5, left: 5, bottom: 5 }}>
            <XAxis
              dataKey='date'
              axisLine={false}
              tickLine={false}
              tick={{ fontSize: 12, fill: theme.colors.textMuted }}
              tickFormatter={value => {
                const date = new Date(value);
                const isLongPeriod = selectedPeriod === '3Y';

                if (isLongPeriod) {
                  // Show year for long periods
                  return date.getFullYear().toString();
                } else {
                  // Show month/day for shorter periods
                  return date.toLocaleDateString('en-US', {
                    month: 'short',
                    day: 'numeric',
                  });
                }
              }}
            />
            <YAxis
              axisLine={false}
              tickLine={false}
              tick={{ fontSize: 12, fill: theme.colors.textMuted }}
              tickFormatter={value => `$${value.toFixed(0)}`}
              domain={['dataMin - 10', 'dataMax + 10']}
            />
            <Tooltip content={<CustomTooltip />} />
            <Line
              type='monotone'
              dataKey='price'
              stroke={isPositive ? theme.colors.gain : theme.colors.loss}
              strokeWidth={2}
              dot={false}
              activeDot={{
                r: 4,
                fill: isPositive ? theme.colors.gain : theme.colors.loss,
                stroke: theme.colors.background,
                strokeWidth: 2,
              }}
            />
          </LineChart>
        </ResponsiveContainer>
      </ChartContainer>
    </Card>
  );
};
