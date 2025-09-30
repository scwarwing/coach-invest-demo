import { PieChart, DollarSign, Target, Briefcase } from 'lucide-react';
import React, { useState, useEffect } from 'react';
import styled from 'styled-components';

import { getLatestPortfolio, Portfolio } from '../services/portfolioService';
import { theme } from '../theme';

interface PortfolioHeaderProps {
  portfolioId: string;
}

const PortfolioInfo = styled.div`
  display: flex;
  flex-direction: column;
  height: 100%;
`;

const PortfolioTitle = styled.h2`
  font-size: ${theme.typography.sizes.xl};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
  display: flex;
  align-items: center;
  gap: ${theme.spacing.sm};
  margin-bottom: ${theme.spacing.lg};
`;

const StatsContainer = styled.div`
  display: flex;
  flex-direction: column;
  gap: ${theme.spacing.lg};
  flex: 1;
`;

const StatCard = styled.div`
  padding: ${theme.spacing.md};
  background: ${theme.colors.backgroundSecondary};
  border-radius: ${theme.borderRadius.md};
  border: 1px solid ${theme.colors.border};
  display: flex;
  align-items: center;
  gap: ${theme.spacing.md};
`;

const StatIcon = styled.div`
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  background-color: ${theme.colors.primary};
  border-radius: ${theme.borderRadius.sm};
  color: ${theme.colors.background};
  flex-shrink: 0;
`;

const StatContent = styled.div`
  flex: 1;
`;

const StatLabel = styled.p`
  font-size: ${theme.typography.sizes.sm};
  color: ${theme.colors.textSecondary};
  margin: 0 0 ${theme.spacing.xs} 0;
`;

const StatValue = styled.div`
  font-size: ${theme.typography.sizes.lg};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
`;

const StatChange = styled.div<{ isPositive: boolean }>`
  font-size: ${theme.typography.sizes.sm};
  font-weight: ${theme.typography.weights.medium};
  color: ${({ isPositive }) => (isPositive ? theme.colors.gain : theme.colors.loss)};
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: ${theme.spacing.xs};

  /* Handle nested divs for ratio display */
  div {
    color: ${theme.colors.textSecondary};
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

export const PortfolioHeader: React.FC<PortfolioHeaderProps> = ({ portfolioId }) => {
  const [currentPortfolio, setCurrentPortfolio] = useState<Portfolio | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchPortfolio = async () => {
      try {
        setLoading(true);
        setError(null);

        const portfolioData = await getLatestPortfolio(portfolioId);
        setCurrentPortfolio(portfolioData);
      } catch (err) {
        setError('Failed to load portfolio data');
        console.error('Error fetching portfolio:', err);
      } finally {
        setLoading(false);
      }
    };

    fetchPortfolio();
  }, [portfolioId]);

  const formatCurrency = (value: number) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    }).format(value);
  };

  const formatPercent = (value: number) => {
    const isPositive = value >= 0;
    return `${isPositive ? '+' : ''}${value.toFixed(2)}%`;
  };

  const countOverweightUnderweight = (activeWeights: Record<string, number>) => {
    let overweight = 0;
    let underweight = 0;

    Object.values(activeWeights).forEach(weight => {
      if (weight > 0) overweight++;
      else if (weight < 0) underweight++;
    });

    return { overweight, underweight };
  };

  if (loading) {
    return (
      <LoadingContainer>
        <div className='animate-pulse'>Loading portfolio information...</div>
      </LoadingContainer>
    );
  }

  if (error || !currentPortfolio) {
    return (
      <ErrorContainer>
        <div>
          <p>{error || 'Portfolio not found'}</p>
        </div>
      </ErrorContainer>
    );
  }

  const isActiveCumReturnPositive = (currentPortfolio.active_cumulative_return || 0) >= 0;

  const { overweight, underweight } = countOverweightUnderweight(
    currentPortfolio.position_active_weights || {}
  );

  return (
    <PortfolioInfo>
      <PortfolioTitle>
        <Briefcase size={20} />
        Portfolio Information
      </PortfolioTitle>

      <StatsContainer>
        {/* Active Cumulative Return - First priority */}
        <StatCard>
          <StatIcon>
            <Target size={16} />
          </StatIcon>
          <StatContent>
            <StatLabel style={{ color: theme.colors.textPrimary }}>
              Active Cumulative Return
            </StatLabel>
            <StatValue
              style={{ color: isActiveCumReturnPositive ? theme.colors.gain : theme.colors.loss }}
            >
              {formatPercent((currentPortfolio.active_cumulative_return || 0) * 100)}
            </StatValue>
            <StatChange isPositive={currentPortfolio.cumulative_return >= 0}>
              <span style={{ color: theme.colors.textSecondary }}>Cumulative Return:</span>{' '}
              {formatPercent((currentPortfolio.cumulative_return || 0) * 100)}
            </StatChange>
          </StatContent>
        </StatCard>

        {/* Holdings with overweight/underweight visualization */}
        <StatCard>
          <StatIcon>
            <PieChart size={16} />
          </StatIcon>
          <StatContent>
            <StatLabel style={{ color: theme.colors.textPrimary }}>Holdings</StatLabel>
            <StatValue>{currentPortfolio.number_of_positions}</StatValue>
            <StatChange isPositive={true}>
              <span style={{ color: theme.colors.gain }}>↑{overweight} Overweight</span>
              {' • '}
              <span style={{ color: theme.colors.loss }}>↓{underweight} Underweight</span>
            </StatChange>
          </StatContent>
        </StatCard>

        {/* Unrealized Gain/Loss */}
        <StatCard>
          <StatIcon>
            <DollarSign size={16} />
          </StatIcon>
          <StatContent>
            <StatLabel style={{ color: theme.colors.textPrimary }}>Unrealized Gain/Loss</StatLabel>
            <StatValue
              style={{
                color:
                  (currentPortfolio.unrealized_gain_loss || 0) >= 0
                    ? theme.colors.gain
                    : theme.colors.loss,
              }}
            >
              {formatCurrency(currentPortfolio.unrealized_gain_loss || 0)}
            </StatValue>
            <StatChange isPositive={(currentPortfolio.realized_gain_loss || 0) >= 0}>
              <span style={{ color: theme.colors.textSecondary }}>Realized Gain/Loss:</span>{' '}
              {formatCurrency(currentPortfolio.realized_gain_loss || 0)}
            </StatChange>
          </StatContent>
        </StatCard>
      </StatsContainer>
    </PortfolioInfo>
  );
};
