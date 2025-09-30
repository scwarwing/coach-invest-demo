import { Info } from 'lucide-react';
import React, { useState, useEffect } from 'react';
import styled from 'styled-components';

import { CoachCommentary } from '../components/CoachCommentary';
import { CoachInsight } from '../components/CoachInsight';
import { ConstituentsPerformance } from '../components/ConstituentsPerformance';
import { ConsultCoach } from '../components/ConsultCoach';
import { PortfolioChart } from '../components/PortfolioChart';
import { PortfolioHeader } from '../components/PortfolioHeader';
import { DEMO_PORTFOLIO_ID } from '../constants';
import { TimeProvider } from '../context/TimeContext';
import { getMarketDataHealth } from '../services/marketDataService';
import { getLatestPortfolio, Portfolio } from '../services/portfolioService';
import { getSyntheticPortfolioHealth } from '../services/syntheticPortfolioService';
import { theme } from '../theme';

const DashboardContainer = styled.div`
  max-width: 1400px;
  margin: 0 auto;
  padding: ${theme.spacing['2xl']};
  min-height: 100vh;
`;

const Header = styled.header`
  margin-bottom: ${theme.spacing['2xl']};
`;

const Title = styled.h1`
  font-size: ${theme.typography.sizes['4xl']};
  font-weight: ${theme.typography.weights.bold};
  color: ${theme.colors.textPrimary};
  margin-bottom: ${theme.spacing.sm};
`;

const Subtitle = styled.p`
  font-size: ${theme.typography.sizes.lg};
  color: ${theme.colors.textSecondary};
  margin-bottom: ${theme.spacing.xl};
`;

// Removed unused styled components

const DisclaimerContainer = styled.div`
  position: fixed;
  top: 20px;
  right: 20px;
  z-index: 1000;
`;

const DisclaimerTrigger = styled.div`
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
`;

const DisclaimerText = styled.span`
  font-size: 12px;
  color: ${theme.colors.textMuted};
  font-weight: 400;
  cursor: pointer;
  transition: color 0.2s ease;
  user-select: none;

  &:hover {
    color: ${theme.colors.textSecondary};
  }
`;

const DisclaimerIcon = styled.div`
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: ${theme.colors.cardBackground};
  border: 1px solid ${theme.colors.border};
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.2s ease;

  &:hover {
    background: ${theme.colors.primary};
    border-color: ${theme.colors.primary};
    transform: scale(1.05);
  }

  svg {
    color: ${theme.colors.textSecondary};
    transition: color 0.2s ease;
  }

  &:hover svg {
    color: white;
  }
`;

const DisclaimerTooltip = styled.div`
  position: absolute;
  top: 40px;
  right: 0;
  width: 400px;
  background: ${theme.colors.cardBackground};
  border: 1px solid ${theme.colors.border};
  border-radius: 8px;
  padding: 16px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
  font-size: 13px;
  line-height: 1.5;
  color: ${theme.colors.textPrimary};
  opacity: 0;
  visibility: hidden;
  transform: translateY(-10px);
  transition: all 0.3s ease;

  &.visible {
    opacity: 1;
    visibility: visible;
    transform: translateY(0);
  }

  h4 {
    margin: 0 0 12px 0;
    font-size: 14px;
    font-weight: 600;
    color: ${theme.colors.primary};
  }

  ul {
    margin: 8px 0;
    padding-left: 16px;
  }

  li {
    margin-bottom: 6px;
    color: ${theme.colors.textSecondary};
  }
`;

const PerformanceSection = styled.div`
  margin-bottom: ${theme.spacing['3xl']};
`;

const PerformanceTitle = styled.h2`
  font-size: ${theme.typography.sizes['2xl']};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
  margin-bottom: ${theme.spacing.lg};
`;

const ConstituentsSection = styled.div`
  margin-bottom: ${theme.spacing['3xl']};
`;

const PortfolioMetricsGrid = styled.div`
  display: grid;
  grid-template-columns: 2fr 1fr;
  gap: ${theme.spacing.xl};
  margin-bottom: ${theme.spacing.xl};

  @media (max-width: ${theme.breakpoints.lg}) {
    grid-template-columns: 1fr;
  }
`;

const MetricsCard = styled.div`
  background: ${theme.colors.cardBackground};
  border-radius: ${theme.spacing.lg};
  padding: ${theme.spacing.xl};
  border: 1px solid ${theme.colors.border};
  box-shadow: ${theme.shadows.sm};
  display: flex;
  flex-direction: column;
`;

const PortfolioInfoCard = styled.div`
  background: ${theme.colors.cardBackground};
  border-radius: ${theme.spacing.lg};
  padding: ${theme.spacing.xl};
  border: 1px solid ${theme.colors.border};
  box-shadow: ${theme.shadows.sm};
  display: flex;
  flex-direction: column;
`;

const LoadingContainer = styled.div`
  display: flex;
  align-items: center;
  justify-content: center;
  height: 400px;
  color: ${theme.colors.textSecondary};
  font-size: ${theme.typography.sizes.lg};
`;

const ErrorContainer = styled.div`
  display: flex;
  align-items: center;
  justify-content: center;
  height: 400px;
  color: ${theme.colors.error};
  text-align: center;
  font-size: ${theme.typography.sizes.lg};
`;

const PerformanceTitleWithSubtitle = styled.div`
  display: flex;
  align-items: baseline;
  gap: ${theme.spacing.md};
  margin-bottom: ${theme.spacing.lg};
`;

const PerformanceSubtitle = styled.span`
  font-size: ${theme.typography.sizes.base};
  font-weight: ${theme.typography.weights.normal};
  color: ${theme.colors.textSecondary};
`;

export const Dashboard: React.FC = () => {
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [selectedPortfolioId] = useState<string>(DEMO_PORTFOLIO_ID);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [healthStatus, setHealthStatus] = useState<{
    synthetic: { status: string; message: string };
    market: { status: string; message: string };
  } | null>(null);
  const [showDisclaimer, setShowDisclaimer] = useState<boolean>(false);

  useEffect(() => {
    const fetchPortfolioData = async () => {
      try {
        setLoading(true);
        setError(null);

        // Fetch portfolio data
        const portfolioData = await getLatestPortfolio(selectedPortfolioId);
        setPortfolio(portfolioData);

        // Check service health
        try {
          const [syntheticHealth, marketHealth] = await Promise.all([
            getSyntheticPortfolioHealth(),
            getMarketDataHealth(),
          ]);
          setHealthStatus({
            synthetic: syntheticHealth,
            market: marketHealth,
          });
        } catch (healthError) {
          console.warn('Health check failed:', healthError);
        }
      } catch (err) {
        setError('Failed to load portfolio data');
        console.error('Error fetching portfolio:', err);
      } finally {
        setLoading(false);
      }
    };

    fetchPortfolioData();
  }, [selectedPortfolioId]);

  if (loading) {
    return (
      <DashboardContainer>
        <LoadingContainer>
          <div className='animate-pulse'>Loading CoachInvest - the AI investment coach...</div>
        </LoadingContainer>
      </DashboardContainer>
    );
  }

  if (error || !portfolio) {
    return (
      <DashboardContainer>
        <ErrorContainer>
          <div>
            <p>{error || 'Portfolio not found'}</p>
            <p style={{ fontSize: theme.typography.sizes.sm, marginTop: theme.spacing.sm }}>
              Please check if the API services are running and the portfolio exists
            </p>
            {healthStatus && (
              <div style={{ marginTop: theme.spacing.md, fontSize: theme.typography.sizes.xs }}>
                <p>Service Status:</p>
                <p>Synthetic Portfolio: {healthStatus.synthetic?.status || 'Unknown'}</p>
                <p>Market Data: {healthStatus.market?.status || 'Unknown'}</p>
              </div>
            )}
          </div>
        </ErrorContainer>
      </DashboardContainer>
    );
  }

  return (
    <TimeProvider>
      <DashboardContainer>
        <DisclaimerContainer>
          <DisclaimerTrigger
            onMouseEnter={() => setShowDisclaimer(true)}
            onMouseLeave={() => setShowDisclaimer(false)}
          >
            <DisclaimerText>Disclaimer</DisclaimerText>
            <DisclaimerIcon>
              <Info size={16} />
            </DisclaimerIcon>
          </DisclaimerTrigger>
          <DisclaimerTooltip className={showDisclaimer ? 'visible' : ''}>
            <h4>Disclaimer</h4>
            <ul>
              <li>
                This is a Minimum Viable Product (MVP) created for the AWS AI Hackathon – Hong Kong.
              </li>
              <li>
                The prototype demonstrates what can be achieved with Kiro, our domain knowledge and
                most importantly vision.
              </li>
              <li>Market data shown here is real and current up to 2025‑06‑30.</li>
              <li>
                All investment figures, performance metrics, and portfolio details are mock‑ups for
                demonstration purposes only.
              </li>
              <li>
                Several features (e.g., alerts, advanced analytics) are placeholders awaiting full
                implementation.
              </li>
            </ul>
          </DisclaimerTooltip>
        </DisclaimerContainer>

        <Header>
          <Title>CoachInvest</Title>
          <Subtitle>Making professional‑grade investing accessible to everyone via AI.</Subtitle>
        </Header>

        {/* Coach's Daily Commentary & Portfolio Information */}
        <PortfolioMetricsGrid>
          <MetricsCard>
            <CoachCommentary portfolioId={selectedPortfolioId} />
          </MetricsCard>
          <PortfolioInfoCard>
            <PortfolioHeader portfolioId={selectedPortfolioId} />
          </PortfolioInfoCard>
        </PortfolioMetricsGrid>

        {/* Coach Insights & Consult Coach Section */}
        <PortfolioMetricsGrid>
          <MetricsCard>
            <CoachInsight portfolioId={selectedPortfolioId} />
          </MetricsCard>
          <PortfolioInfoCard>
            <ConsultCoach portfolioId={selectedPortfolioId} />
          </PortfolioInfoCard>
        </PortfolioMetricsGrid>

        {/* Performance Comparison Chart */}
        <PerformanceSection>
          <PerformanceTitleWithSubtitle>
            <PerformanceTitle>Portfolio vs Benchmark Performance</PerformanceTitle>
            {portfolio && <PerformanceSubtitle>— {portfolio.name}</PerformanceSubtitle>}
          </PerformanceTitleWithSubtitle>
          <PortfolioChart portfolioId={selectedPortfolioId} height={400} />
        </PerformanceSection>

        {/* Portfolio Constituents */}
        <ConstituentsSection>
          <ConstituentsPerformance portfolioId={selectedPortfolioId} />
        </ConstituentsSection>
      </DashboardContainer>
    </TimeProvider>
  );
};
