import React, { useState, useEffect } from 'react';
import { PieChart, Pie, Cell, ResponsiveContainer } from 'recharts';
import styled from 'styled-components';

import { CustomMetrics as CustomMetricsType } from '../services/apiService';
import { theme } from '../theme';

interface CustomMetricsProps {
  portfolioId: string;
}

const MetricsContainer = styled.div`
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: ${theme.spacing.xl};

  @media (max-width: ${theme.breakpoints.md}) {
    grid-template-columns: 1fr;
    gap: ${theme.spacing.lg};
  }
`;

const MetricCard = styled.div`
  text-align: center;
  padding: ${theme.spacing.lg};
  border-radius: ${theme.borderRadius.lg};
  background: linear-gradient(
    135deg,
    ${theme.colors.backgroundSecondary} 0%,
    ${theme.colors.backgroundTertiary} 100%
  );
  border: 1px solid ${theme.colors.border};
  position: relative;
  height: 300px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
`;

const DonutContainer = styled.div`
  position: relative;
  height: 180px;
  width: 180px;
  margin: 0 auto ${theme.spacing.md} auto;
`;

const DonutCenter = styled.div`
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  text-align: center;
  z-index: 10;
`;

const CenterScore = styled.div<{ score: number }>`
  font-size: ${theme.typography.sizes['3xl']};
  font-weight: ${theme.typography.weights.bold};
  color: ${({ score }) =>
    score >= 75
      ? theme.colors.gain
      : score >= 60
        ? theme.colors.primary
        : score >= 40
          ? theme.colors.warning
          : theme.colors.loss};
  line-height: 1;
`;

const CenterLabel = styled.div`
  font-size: ${theme.typography.sizes.sm};
  color: ${theme.colors.textMuted};
  margin-top: 4px;
  font-weight: ${theme.typography.weights.medium};
`;

const MetricTitle = styled.h3`
  font-size: ${theme.typography.sizes.lg};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
  margin-bottom: ${theme.spacing.md};
`;

const ScoreDescription = styled.p`
  font-size: ${theme.typography.sizes.sm};
  color: ${theme.colors.textSecondary};
  line-height: 1.4;
`;

const LoadingContainer = styled.div`
  display: flex;
  align-items: center;
  justify-content: center;
  height: 120px;
  color: ${theme.colors.textSecondary};
`;

const ErrorContainer = styled.div`
  display: flex;
  align-items: center;
  justify-content: center;
  height: 120px;
  color: ${theme.colors.error};
  text-align: center;
`;

const getScoreDescription = (score: number, _metric: string) => {
  const benchmarkDiff = score - 50;
  const absDiff = Math.abs(benchmarkDiff);

  if (absDiff < 5) {
    return `Performing in line with benchmark`;
  } else if (benchmarkDiff > 0) {
    return `${absDiff.toFixed(0)} points above benchmark`;
  } else {
    return `${absDiff.toFixed(0)} points below benchmark`;
  }
};

const getScoreColor = (score: number) => {
  if (score >= 75) return theme.colors.gain;
  if (score >= 60) return theme.colors.primary;
  if (score >= 40) return theme.colors.warning;
  return theme.colors.loss;
};

const createDonutData = (score: number) => [
  { value: score, fill: getScoreColor(score) },
  { value: 100 - score, fill: theme.colors.backgroundSecondary },
];

export const CustomMetrics: React.FC<CustomMetricsProps> = ({ portfolioId }) => {
  const [metrics, setMetrics] = useState<CustomMetricsType | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchMetrics = async () => {
      try {
        setLoading(true);
        setError(null);

        // For now, generate mock data until backend is updated
        const mockMetrics: CustomMetricsType = {
          buying: 67.5, // Above benchmark
          sizing: 45.2, // Below benchmark
          selling: 58.8, // Above benchmark
          benchmark_name: 'S&P 500 Index',
        };

        // Simulate API delay
        await new Promise(resolve => setTimeout(resolve, 500));
        setMetrics(mockMetrics);
      } catch (err) {
        setError('Failed to load custom metrics');
        console.error('Error fetching custom metrics:', err);
      } finally {
        setLoading(false);
      }
    };

    fetchMetrics();
  }, [portfolioId]);

  if (loading) {
    return (
      <LoadingContainer>
        <div className='animate-pulse'>Loading portfolio metrics...</div>
      </LoadingContainer>
    );
  }

  if (error || !metrics) {
    return (
      <ErrorContainer>
        <div>
          <p>{error || 'No metrics available'}</p>
        </div>
      </ErrorContainer>
    );
  }

  const metricsData = [
    {
      title: 'Buying',
      score: metrics.buying,
      description: getScoreDescription(metrics.buying, 'buying'),
      donutData: createDonutData(metrics.buying),
    },
    {
      title: 'Sizing',
      score: metrics.sizing,
      description: getScoreDescription(metrics.sizing, 'sizing'),
      donutData: createDonutData(metrics.sizing),
    },
    {
      title: 'Selling',
      score: metrics.selling,
      description: getScoreDescription(metrics.selling, 'selling'),
      donutData: createDonutData(metrics.selling),
    },
  ];

  return (
    <MetricsContainer>
      {metricsData.map(metric => (
        <MetricCard key={metric.title}>
          <MetricTitle>{metric.title}</MetricTitle>
          <DonutContainer>
            <ResponsiveContainer width='100%' height='100%'>
              <PieChart>
                <Pie
                  data={metric.donutData}
                  cx='50%'
                  cy='50%'
                  innerRadius={65}
                  outerRadius={85}
                  startAngle={90}
                  endAngle={450}
                  dataKey='value'
                  stroke='none'
                >
                  {metric.donutData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.fill} />
                  ))}
                </Pie>
              </PieChart>
            </ResponsiveContainer>
            <DonutCenter>
              <CenterScore score={metric.score}>{metric.score.toFixed(0)}</CenterScore>
              <CenterLabel>Score</CenterLabel>
            </DonutCenter>
          </DonutContainer>
          <ScoreDescription>{metric.description}</ScoreDescription>
        </MetricCard>
      ))}
    </MetricsContainer>
  );
};
