import { TrendingUp, TrendingDown, ArrowUp, ArrowDown } from 'lucide-react';
import React, { useState, useEffect } from 'react';
import styled from 'styled-components';

import { useTimeContext, TimePeriod } from '../context/TimeContext';
import { getCurrentPrices, getMarketData } from '../services/marketDataService';
import { getLatestPortfolio } from '../services/portfolioService';
import { theme } from '../theme';

import { Card } from './Card';
import { StockChart } from './StockChart';

interface ConstituentsPerformanceProps {
  portfolioId: string;
}

const ConstituentsContainer = styled.div`
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: ${theme.spacing.xl};
`;

const ConstituentSummary = styled.div`
  margin-bottom: ${theme.spacing.xl};
`;

const HoldingsLayout = styled.div`
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: ${theme.spacing.xl};
  margin-bottom: ${theme.spacing.xl};

  @media (max-width: ${theme.breakpoints.lg}) {
    grid-template-columns: 1fr;
  }
`;

const HoldingsSection = styled.div`
  display: flex;
  flex-direction: column;
`;

const SectionTitle = styled.h4`
  font-size: ${theme.typography.sizes.lg};
  font-weight: ${theme.typography.weights.medium};
  color: ${theme.colors.textPrimary};
  margin-bottom: ${theme.spacing.md};
  display: flex;
  align-items: center;
  gap: ${theme.spacing.sm};
`;

const OverweightTitle = styled(SectionTitle)`
  color: ${theme.colors.gain};
`;

const UnderweightTitle = styled(SectionTitle)`
  color: ${theme.colors.loss};
`;

const SummaryHeader = styled.div`
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: ${theme.spacing.lg};
`;

const SummaryTitle = styled.h3`
  font-size: ${theme.typography.sizes.xl};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
`;

const SortControls = styled.div`
  display: flex;
  align-items: center;
  gap: ${theme.spacing.md};
`;

const SortSelect = styled.select`
  padding: ${theme.spacing.sm} ${theme.spacing.md};
  border: 1px solid ${theme.colors.border};
  border-radius: ${theme.borderRadius.md};
  background-color: ${theme.colors.backgroundSecondary};
  color: ${theme.colors.textPrimary};
  font-size: ${theme.typography.sizes.sm};
  cursor: pointer;

  &:focus {
    outline: none;
    border-color: ${theme.colors.primary};
  }
`;

const SortButton = styled.button<{ active: boolean }>`
  display: flex;
  align-items: center;
  justify-content: center;
  padding: ${theme.spacing.sm};
  border: 1px solid ${theme.colors.border};
  border-radius: ${theme.borderRadius.md};
  background-color: ${({ active }) =>
    active ? theme.colors.primary : theme.colors.backgroundSecondary};
  color: ${({ active }) => (active ? theme.colors.textPrimary : theme.colors.textSecondary)};
  cursor: pointer;
  transition: all 0.2s ease;

  &:hover {
    background-color: ${({ active }) =>
      active ? theme.colors.primaryDark : theme.colors.backgroundTertiary};
  }

  &:focus {
    outline: none;
    border-color: ${theme.colors.primary};
  }
`;

const ConstituentsList = styled.div`
  display: grid;
  gap: ${theme.spacing.md};
`;

const ConstituentItem = styled.div`
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: ${theme.spacing.md} ${theme.spacing.lg};
  background-color: ${theme.colors.backgroundSecondary};
  border-radius: ${theme.borderRadius.md};
  border: 1px solid ${theme.colors.border};
  transition: all 0.2s ease;
  position: relative;
  overflow: hidden;

  &:hover {
    background-color: ${theme.colors.backgroundTertiary};
    border-color: ${theme.colors.borderLight};
  }
`;

const WeightBar = styled.div<{ weight: number }>`
  position: absolute;
  left: 0;
  top: 0;
  height: 100%;
  width: ${({ weight }) => Math.max(weight * 2, 8)}%;
  background: linear-gradient(90deg, ${theme.colors.primary}15 0%, ${theme.colors.primary}25 100%);
  border-radius: ${theme.borderRadius.md};
  transition: width 0.3s ease;
`;

const ConstituentContent = styled.div`
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  position: relative;
  z-index: 2;
`;

const ConstituentInfo = styled.div`
  display: flex;
  flex-direction: column;
  flex: 1;
`;

const ConstituentSymbol = styled.span`
  font-size: ${theme.typography.sizes.base};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
`;

const ConstituentName = styled.span`
  font-size: ${theme.typography.sizes.sm};
  color: ${theme.colors.textSecondary};
  margin-top: 2px;
`;

const ConstituentWeight = styled.div`
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: 2px;
`;

const ActiveWeightLabel = styled.span<{ isPositive: boolean }>`
  font-size: ${theme.typography.sizes.sm};
  font-weight: ${theme.typography.weights.semibold};
  color: ${({ isPositive }) => (isPositive ? theme.colors.gain : theme.colors.loss)};
`;

const PositionWeightLabel = styled.span`
  font-size: ${theme.typography.sizes.xs};
  color: ${theme.colors.textMuted};
`;

const ConstituentMetrics = styled.div`
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: ${theme.spacing.xs};
`;

const ConstituentPrice = styled.span`
  font-size: ${theme.typography.sizes.base};
  font-weight: ${theme.typography.weights.medium};
  color: ${theme.colors.textPrimary};
`;

const ConstituentReturn = styled.span<{ isPositive: boolean }>`
  font-size: ${theme.typography.sizes.sm};
  font-weight: ${theme.typography.weights.medium};
  color: ${({ isPositive }) => (isPositive ? theme.colors.gain : theme.colors.loss)};
  display: flex;
  align-items: center;
  gap: 4px;
`;

const PerformancePeriods = styled.div`
  display: flex;
  gap: ${theme.spacing.md};
  font-size: ${theme.typography.sizes.xs};
  color: ${theme.colors.textMuted};
`;

const PeriodReturn = styled.span<{ isPositive: boolean }>`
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

const ChartSection = styled.div`
  margin-top: ${theme.spacing['2xl']};
`;

const ChartSectionHeader = styled.div`
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: ${theme.spacing.lg};
`;

const ChartSectionTitle = styled.h3`
  font-size: ${theme.typography.sizes.xl};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
`;

const TimeframeButtons = styled.div`
  display: flex;
  gap: ${theme.spacing.sm};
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

interface ConstituentData {
  symbol: string;
  name: string;
  weight: number;
  active_weight: number;
  currentPrice: number;
  market_value: number;
  return_1d: number;
  return_1w: number;
  return_1m: number;
  return_1y: number;
  isOverweight: boolean;
}

export const ConstituentsPerformance: React.FC<ConstituentsPerformanceProps> = ({
  portfolioId,
}) => {
  const [constituents, setConstituents] = useState<ConstituentData[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sortField, setSortField] = useState<string>('weight');
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('desc');

  // Use shared time context for all stock charts
  const { selectedPeriod, setSelectedPeriod } = useTimeContext();

  const timeframes = [
    { label: '3Y', period: '3Y' as TimePeriod },
    { label: '1Y', period: '1Y' as TimePeriod },
    { label: '1M', period: '1M' as TimePeriod },
    { label: '1W', period: '1W' as TimePeriod },
  ];

  useEffect(() => {
    const fetchConstituents = async () => {
      try {
        setLoading(true);
        setError(null);

        // Get portfolio data to get position weights and tickers
        const portfolio = await getLatestPortfolio(portfolioId);

        // Get current prices for all tickers
        const marketData = await getCurrentPrices(portfolio.tickers);

        // Get historical market data for returns calculation
        // TODO: Use historical data for real return calculations
        await getMarketData(portfolio.tickers);

        // Create constituent data combining portfolio weights and market prices
        const constituentsData: ConstituentData[] = portfolio.tickers.map(ticker => {
          const weight = (portfolio.position_weights?.[ticker] || 0) * 100; // Convert to percentage
          const active_weight = (portfolio.position_active_weights?.[ticker] || 0) * 100; // Convert to percentage
          const currentPrice = marketData[ticker] || 0;
          const market_value =
            portfolio.total_market_value * (portfolio.position_weights?.[ticker] || 0);

          return {
            symbol: ticker,
            name: getCompanyName(ticker), // Helper function for company names
            weight: Number(weight) || 0,
            active_weight: Number(active_weight) || 0,
            currentPrice: Number(currentPrice) || 0,
            market_value: Number(market_value) || 0,
            isOverweight: (Number(active_weight) || 0) >= 0,
            // TODO: Calculate real returns from historical market data
            // For now using mock data - in production these would come from market data service
            return_1d: (Math.random() - 0.5) * 4, // -2% to +2%
            return_1w: (Math.random() - 0.5) * 8, // -4% to +4%
            return_1m: (Math.random() - 0.5) * 20, // -10% to +10%
            return_1y: (Math.random() - 0.3) * 60, // -18% to +42%
          };
        });

        setConstituents(constituentsData);
      } catch (err) {
        setError('Failed to load constituents data');
        console.error('Error fetching constituents:', err);
      } finally {
        setLoading(false);
      }
    };

    fetchConstituents();
  }, [portfolioId]);

  // Helper function to get company names (in production, this would come from market data)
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

  const formatCurrency = (value: number) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(value);
  };

  const formatPercent = (value: number) => {
    const isPositive = value >= 0;
    return `${isPositive ? '+' : ''}${value.toFixed(2)}%`;
  };

  const sortedConstituents = [...constituents].sort((a, b) => {
    let aValue: number;
    let bValue: number;

    switch (sortField) {
      case 'weight':
        aValue = a.weight;
        bValue = b.weight;
        break;
      case 'return_1d':
        aValue = a.return_1d;
        bValue = b.return_1d;
        break;
      case 'return_1w':
        aValue = a.return_1w;
        bValue = b.return_1w;
        break;
      case 'return_1m':
        aValue = a.return_1m;
        bValue = b.return_1m;
        break;
      case 'return_1y':
        aValue = a.return_1y;
        bValue = b.return_1y;
        break;
      default:
        aValue = a.weight;
        bValue = b.weight;
    }

    if (sortDirection === 'asc') {
      return aValue - bValue;
    } else {
      return bValue - aValue;
    }
  });

  const handleSortFieldChange = (field: string) => {
    if (field === sortField) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setSortField(field);
      setSortDirection('desc');
    }
  };

  const toggleSortDirection = () => {
    setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
  };

  if (loading) {
    return (
      <Card>
        <LoadingContainer>
          <div className='animate-pulse'>Loading portfolio constituents...</div>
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

  return (
    <>
      <Card>
        <ConstituentSummary>
          <SummaryHeader>
            <SummaryTitle>Portfolio Holdings</SummaryTitle>
            <SortControls>
              <SortSelect value={sortField} onChange={e => handleSortFieldChange(e.target.value)}>
                <option value='weight'>Holding Weight</option>
                <option value='return_1d'>1 Day Return</option>
                <option value='return_1w'>1 Week Return</option>
                <option value='return_1m'>1 Month Return</option>
                <option value='return_1y'>1 Year Return</option>
              </SortSelect>
              <SortButton
                active={sortDirection === 'desc'}
                onClick={toggleSortDirection}
                title={`Sort ${sortDirection === 'desc' ? 'Descending' : 'Ascending'}`}
              >
                {sortDirection === 'desc' ? <ArrowDown size={16} /> : <ArrowUp size={16} />}
              </SortButton>
            </SortControls>
          </SummaryHeader>
          <HoldingsLayout>
            {/* Overweight Holdings */}
            <HoldingsSection>
              <OverweightTitle>
                ↑ Overweight Holdings ({sortedConstituents.filter(c => c.isOverweight).length})
              </OverweightTitle>
              <ConstituentsList>
                {sortedConstituents
                  .filter(constituent => constituent.isOverweight)
                  .map(constituent => {
                    const isDayPositive = constituent.return_1d >= 0;

                    return (
                      <ConstituentItem key={constituent.symbol}>
                        <WeightBar weight={constituent.weight} />
                        <ConstituentContent>
                          <ConstituentInfo>
                            <ConstituentSymbol>{constituent.symbol}</ConstituentSymbol>
                            <ConstituentName>
                              {constituent.name.length > 25
                                ? `${constituent.name.substring(0, 25)}...`
                                : constituent.name}
                            </ConstituentName>
                            <ConstituentWeight>
                              <ActiveWeightLabel isPositive={constituent.active_weight >= 0}>
                                Active Weight: {constituent.active_weight >= 0 ? '+' : ''}
                                {constituent.active_weight.toFixed(1)}%
                              </ActiveWeightLabel>
                              <PositionWeightLabel>
                                Position Weight: {constituent.weight.toFixed(1)}%
                              </PositionWeightLabel>
                            </ConstituentWeight>
                          </ConstituentInfo>

                          <ConstituentMetrics>
                            <ConstituentPrice>
                              {formatCurrency(constituent.currentPrice)}
                            </ConstituentPrice>
                            <ConstituentReturn isPositive={isDayPositive}>
                              {isDayPositive ? (
                                <TrendingUp size={12} />
                              ) : (
                                <TrendingDown size={12} />
                              )}
                              {formatPercent(constituent.return_1d)}
                            </ConstituentReturn>
                            <PerformancePeriods>
                              <span>
                                1W:{' '}
                                <PeriodReturn isPositive={constituent.return_1w >= 0}>
                                  {formatPercent(constituent.return_1w)}
                                </PeriodReturn>
                              </span>
                              <span>
                                1M:{' '}
                                <PeriodReturn isPositive={constituent.return_1m >= 0}>
                                  {formatPercent(constituent.return_1m)}
                                </PeriodReturn>
                              </span>
                              <span>
                                1Y:{' '}
                                <PeriodReturn isPositive={constituent.return_1y >= 0}>
                                  {formatPercent(constituent.return_1y)}
                                </PeriodReturn>
                              </span>
                            </PerformancePeriods>
                          </ConstituentMetrics>
                        </ConstituentContent>
                      </ConstituentItem>
                    );
                  })}
              </ConstituentsList>
            </HoldingsSection>

            {/* Underweight Holdings */}
            <HoldingsSection>
              <UnderweightTitle>
                ↓ Underweight Holdings ({sortedConstituents.filter(c => !c.isOverweight).length})
              </UnderweightTitle>
              <ConstituentsList>
                {sortedConstituents
                  .filter(constituent => !constituent.isOverweight)
                  .map(constituent => {
                    const isDayPositive = constituent.return_1d >= 0;

                    return (
                      <ConstituentItem key={constituent.symbol}>
                        <WeightBar weight={constituent.weight} />
                        <ConstituentContent>
                          <ConstituentInfo>
                            <ConstituentSymbol>{constituent.symbol}</ConstituentSymbol>
                            <ConstituentName>
                              {constituent.name.length > 25
                                ? `${constituent.name.substring(0, 25)}...`
                                : constituent.name}
                            </ConstituentName>
                            <ConstituentWeight>
                              <ActiveWeightLabel isPositive={constituent.active_weight >= 0}>
                                Active Weight: {constituent.active_weight >= 0 ? '+' : ''}
                                {constituent.active_weight.toFixed(1)}%
                              </ActiveWeightLabel>
                              <PositionWeightLabel>
                                Position Weight: {constituent.weight.toFixed(1)}%
                              </PositionWeightLabel>
                            </ConstituentWeight>
                          </ConstituentInfo>

                          <ConstituentMetrics>
                            <ConstituentPrice>
                              {formatCurrency(constituent.currentPrice)}
                            </ConstituentPrice>
                            <ConstituentReturn isPositive={isDayPositive}>
                              {isDayPositive ? (
                                <TrendingUp size={12} />
                              ) : (
                                <TrendingDown size={12} />
                              )}
                              {formatPercent(constituent.return_1d)}
                            </ConstituentReturn>
                            <PerformancePeriods>
                              <span>
                                1W:{' '}
                                <PeriodReturn isPositive={constituent.return_1w >= 0}>
                                  {formatPercent(constituent.return_1w)}
                                </PeriodReturn>
                              </span>
                              <span>
                                1M:{' '}
                                <PeriodReturn isPositive={constituent.return_1m >= 0}>
                                  {formatPercent(constituent.return_1m)}
                                </PeriodReturn>
                              </span>
                              <span>
                                1Y:{' '}
                                <PeriodReturn isPositive={constituent.return_1y >= 0}>
                                  {formatPercent(constituent.return_1y)}
                                </PeriodReturn>
                              </span>
                            </PerformancePeriods>
                          </ConstituentMetrics>
                        </ConstituentContent>
                      </ConstituentItem>
                    );
                  })}
              </ConstituentsList>
            </HoldingsSection>
          </HoldingsLayout>
        </ConstituentSummary>
      </Card>

      <ChartSection>
        <ChartSectionHeader>
          <ChartSectionTitle>Individual Holdings Performance</ChartSectionTitle>
          <TimeframeButtons>
            {timeframes.map(tf => (
              <TimeframeButton
                key={tf.label}
                active={selectedPeriod === tf.period}
                onClick={() => setSelectedPeriod(tf.period)}
              >
                {tf.label}
              </TimeframeButton>
            ))}
          </TimeframeButtons>
        </ChartSectionHeader>
        <ConstituentsContainer>
          {sortedConstituents.map(constituent => (
            <StockChart
              key={constituent.symbol}
              symbol={constituent.symbol}
              height={250}
              showDetails={true}
              showTimeSelector={false}
              showTickerOnly={true}
            />
          ))}
        </ConstituentsContainer>
      </ChartSection>
    </>
  );
};
