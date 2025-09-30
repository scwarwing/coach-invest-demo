import React, { useState, useEffect } from 'react';
import { LineChart, Line, XAxis, YAxis, ResponsiveContainer, Tooltip, Legend } from 'recharts';
import styled from 'styled-components';

import { DEMO_USER_ID, DEFAULT_END_DATE } from '../constants';
import { useTimeContext, TimePeriod } from '../context/TimeContext';
import { getPortfolioSnapshots } from '../services/portfolioService';
import { getSyntheticPortfolioSnapshots } from '../services/syntheticPortfolioService';
import { theme } from '../theme';

import { Card } from './Card';

interface PortfolioChartProps {
  portfolioId: string;
  height?: number;
  onTimeframeChange?: (timeframe: string) => void;
}

const ChartContainer = styled.div<{ height: number }>`
  width: 100%;
  height: ${({ height }) => height}px;
  position: relative;
`;

const ChartHeader = styled.div`
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: ${theme.spacing.lg};
`;

const ChartTitle = styled.h3`
  font-size: ${theme.typography.sizes.lg};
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

// Types for chart components
interface TooltipPayload {
  dataKey: string;
  value: number;
  color: string;
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: TooltipPayload[];
  label?: string;
}

// Custom tooltip component
const CustomTooltip = ({ active, payload, label }: CustomTooltipProps) => {
  if (active && payload && payload.length) {
    const portfolioData = payload.find(p => p.dataKey === 'portfolio_return');
    const benchmarkData = payload.find(p => p.dataKey === 'benchmark_return');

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
        {portfolioData && (
          <p style={{ color: theme.colors.primary, fontWeight: theme.typography.weights.medium }}>
            Portfolio: {portfolioData.value >= 0 ? '+' : ''}
            {portfolioData.value.toFixed(2)}%
          </p>
        )}
        {benchmarkData && (
          <p
            style={{
              color: theme.colors.textSecondary,
              fontWeight: theme.typography.weights.medium,
            }}
          >
            Benchmark: {benchmarkData.value >= 0 ? '+' : ''}
            {benchmarkData.value.toFixed(2)}%
          </p>
        )}
      </div>
    );
  }
  return null;
};

interface ChartDataPoint {
  date: string;
  portfolio_return: number;
  benchmark_return: number;
}

export const PortfolioChart: React.FC<PortfolioChartProps> = ({
  portfolioId,
  height = 400,
  onTimeframeChange,
}) => {
  const [comparisonData, setComparisonData] = useState<ChartDataPoint[]>([]);
  const { selectedPeriod, setSelectedPeriod } = useTimeContext();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const timeframes = [
    { label: '3Y', period: '3Y' as TimePeriod },
    { label: '1Y', period: '1Y' as TimePeriod },
    { label: '1M', period: '1M' as TimePeriod },
  ];

  useEffect(() => {
    const fetchComparisonData = async () => {
      try {
        setLoading(true);
        setError(null);

        // Calculate date range based on selected period
        // Use global end_date as the timeline end
        const endDate = new Date(DEFAULT_END_DATE);
        const startDate = new Date();

        switch (selectedPeriod) {
          case '1M':
            startDate.setTime(endDate.getTime());
            startDate.setMonth(endDate.getMonth() - 1);
            break;
          case '1Y':
            startDate.setTime(endDate.getTime());
            startDate.setFullYear(endDate.getFullYear() - 1);
            break;
          case '3Y':
            startDate.setTime(endDate.getTime());
            startDate.setFullYear(endDate.getFullYear() - 3);
            break;
          default:
            startDate.setTime(endDate.getTime());
            startDate.setFullYear(endDate.getFullYear() - 1);
        }

        const startDateStr = startDate.toISOString().split('T')[0];
        const endDateStr = endDate.toISOString().split('T')[0];

        // Fetch both portfolio and benchmark data
        const [portfolioSnapshots, benchmarkSnapshots] = await Promise.all([
          getPortfolioSnapshots(portfolioId, startDateStr, endDateStr),
          getSyntheticPortfolioSnapshots(DEMO_USER_ID, portfolioId, startDateStr, endDateStr),
        ]);

        // Combine data by date
        const dataMap = new Map<string, ChartDataPoint>();

        // Add portfolio data
        portfolioSnapshots.forEach(snapshot => {
          const date = snapshot.trading_date.split('T')[0];
          dataMap.set(date, {
            date,
            portfolio_return: snapshot.cumulative_return * 100,
            benchmark_return: 0,
          });
        });

        // Add benchmark data
        benchmarkSnapshots.forEach(snapshot => {
          const date = snapshot.trading_date.split('T')[0];
          const existing = dataMap.get(date);
          if (existing) {
            existing.benchmark_return = snapshot.cumulative_return * 100;
          } else {
            dataMap.set(date, {
              date,
              portfolio_return: 0,
              benchmark_return: snapshot.cumulative_return * 100,
            });
          }
        });

        // Convert to array and sort by date
        const chartData = Array.from(dataMap.values()).sort(
          (a, b) => new Date(a.date).getTime() - new Date(b.date).getTime()
        );

        // Debug: Check data loading
        // console.log('Portfolio Chart Data:', {
        //   selectedPeriod,
        //   portfolioSnapshots: portfolioSnapshots.length,
        //   benchmarkSnapshots: benchmarkSnapshots.length,
        //   chartData: chartData.length,
        //   sampleData: chartData.slice(0, 3),
        // });

        setComparisonData(chartData);
      } catch (err) {
        setError('Failed to load comparison data');
        console.error('Error fetching comparison data:', err);
      } finally {
        setLoading(false);
      }
    };

    fetchComparisonData();
  }, [portfolioId, selectedPeriod]);

  if (loading) {
    return (
      <Card>
        <LoadingContainer>
          <div className='animate-pulse'>Loading portfolio comparison...</div>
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
    <Card>
      <ChartHeader>
        <ChartTitle>Cumulative Returns</ChartTitle>
        <TimeframeButtons>
          {timeframes.map(tf => (
            <TimeframeButton
              key={tf.label}
              active={selectedPeriod === tf.period}
              onClick={() => {
                setSelectedPeriod(tf.period);
                onTimeframeChange?.(tf.period);
              }}
            >
              {tf.label}
            </TimeframeButton>
          ))}
        </TimeframeButtons>
      </ChartHeader>

      <ChartContainer height={height}>
        <ResponsiveContainer width='100%' height='100%'>
          <LineChart data={comparisonData} margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
            <XAxis
              dataKey='date'
              axisLine={false}
              tickLine={false}
              tick={{ fontSize: 12, fill: theme.colors.textMuted }}
              interval={
                selectedPeriod === '3Y'
                  ? 'preserveStartEnd'
                  : selectedPeriod === '1Y'
                    ? Math.ceil(comparisonData.length / 6)
                    : selectedPeriod === '1M'
                      ? Math.ceil(comparisonData.length / 5)
                      : 'preserveStartEnd'
              }
              tickFormatter={value => {
                const date = new Date(value);
                const isLongPeriod = selectedPeriod === '3Y' || selectedPeriod === '1Y';

                if (isLongPeriod) {
                  // Show MMM-YYYY for 1Y and 3Y periods
                  return date.toLocaleDateString('en-US', {
                    month: 'short',
                    year: 'numeric',
                  });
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
              tickFormatter={value => `${value >= 0 ? '+' : ''}${value.toFixed(1)}%`}
            />
            <Tooltip content={<CustomTooltip />} />
            <Legend />
            <Line
              type='monotone'
              dataKey='portfolio_return'
              stroke={theme.colors.primary}
              strokeWidth={2}
              dot={false}
              name='Portfolio'
              activeDot={{
                r: 4,
                fill: theme.colors.primary,
                stroke: theme.colors.background,
                strokeWidth: 2,
              }}
            />
            <Line
              type='monotone'
              dataKey='benchmark_return'
              stroke={theme.colors.textSecondary}
              strokeWidth={2}
              dot={false}
              name='Benchmark'
              strokeDasharray='5 5'
              activeDot={{
                r: 4,
                fill: theme.colors.textSecondary,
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
