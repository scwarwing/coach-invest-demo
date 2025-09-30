import { Brain, TrendingUp, TrendingDown, Target, BarChart3, Lightbulb } from 'lucide-react';
import React, { useState, useEffect, useRef, useCallback } from 'react';
import styled from 'styled-components';

import { getPortfolioCommentary, InsightData } from '../services/commentaryService';
import { theme } from '../theme';

interface CoachInsightProps {
  portfolioId: string;
}

const CoachContainer = styled.div`
  margin-bottom: ${theme.spacing['2xl']};
`;

const CoachHeader = styled.div`
  margin-bottom: ${theme.spacing.xl};
`;

const CoachTitle = styled.h2`
  font-size: ${theme.typography.sizes.xl};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
  display: flex;
  align-items: center;
  gap: ${theme.spacing.sm};
  margin-bottom: ${theme.spacing.sm};
`;

const CoachSubtitle = styled.p`
  font-size: ${theme.typography.sizes.sm};
  color: ${theme.colors.textSecondary};
  margin: 0;
`;

const InsightsGrid = styled.div`
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: ${theme.spacing.lg};

  @media (max-width: ${theme.breakpoints.md}) {
    grid-template-columns: 1fr;
  }
`;

const InsightCard = styled.div<{ insightType: string }>`
  background: ${theme.colors.backgroundSecondary};
  border-radius: ${theme.borderRadius.lg};
  padding: ${theme.spacing.lg};
  border: 1px solid ${theme.colors.borderLight};
  position: relative;
  transition: all 0.2s ease;
  display: flex;
  flex-direction: column;
  min-height: 200px;

  &:hover {
    background: ${theme.colors.backgroundTertiary};
    transform: translateY(-2px);
    box-shadow: ${theme.shadows.md};
  }

  &::before {
    content: '';
    position: absolute;
    top: 0;
    left: 0;
    width: 4px;
    height: 100%;
    background: ${({ insightType }) => {
      switch (insightType) {
        case 'buy':
          return theme.colors.gain;
        case 'sell':
          return theme.colors.loss;
        case 'sizing':
          return theme.colors.warning;
        case 'market':
          return theme.colors.primary;
        default:
          return theme.colors.textSecondary;
      }
    }};
    border-radius: ${theme.borderRadius.lg} 0 0 ${theme.borderRadius.lg};
  }
`;

const InsightBadge = styled.div<{ insightType: string }>`
  display: inline-flex;
  align-items: center;
  gap: ${theme.spacing.xs};
  padding: ${theme.spacing.xs} ${theme.spacing.sm};
  border-radius: ${theme.borderRadius.sm};
  font-size: ${theme.typography.sizes.xs};
  font-weight: ${theme.typography.weights.semibold};
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-bottom: ${theme.spacing.md};
  width: fit-content;
  background: ${({ insightType }) => {
    switch (insightType) {
      case 'buy':
        return `${theme.colors.gain}20`;
      case 'sell':
        return `${theme.colors.loss}20`;
      case 'sizing':
        return `${theme.colors.warning}20`;
      case 'market':
        return `${theme.colors.primary}20`;
      default:
        return `${theme.colors.textSecondary}20`;
    }
  }};
  color: ${({ insightType }) => {
    switch (insightType) {
      case 'buy':
        return theme.colors.gain;
      case 'sell':
        return theme.colors.loss;
      case 'sizing':
        return theme.colors.warning;
      case 'market':
        return theme.colors.primary;
      default:
        return theme.colors.textSecondary;
    }
  }};
`;

const InsightTitle = styled.h3`
  font-size: ${theme.typography.sizes.lg};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
  margin-bottom: ${theme.spacing.sm};
  line-height: 1.3;
`;

const InsightDescription = styled.p`
  font-size: ${theme.typography.sizes.sm};
  color: ${theme.colors.textSecondary};
  line-height: 1.5;
  margin-bottom: ${theme.spacing.md};
  flex-grow: 1;
`;

const ConfidenceContainer = styled.div`
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: ${theme.spacing.sm};
  margin-top: auto;
  padding-top: ${theme.spacing.sm};
`;

const ConfidenceLabel = styled.span`
  font-size: ${theme.typography.sizes.xs};
  color: ${theme.colors.textMuted};
  font-weight: ${theme.typography.weights.medium};
`;

const ConfidenceBadge = styled.span<{ level: 'high' | 'medium' | 'low' }>`
  padding: ${theme.spacing.xs} ${theme.spacing.sm};
  border-radius: ${theme.borderRadius.sm};
  font-size: ${theme.typography.sizes.xs};
  font-weight: ${theme.typography.weights.semibold};
  text-transform: uppercase;
  letter-spacing: 0.5px;
  background: ${({ level }) => {
    switch (level) {
      case 'high':
        return '#10B98120'; // Emerald green background
      case 'medium':
        return '#F59E0B20'; // Amber background
      case 'low':
        return '#6B728020'; // Gray background
      default:
        return `${theme.colors.textSecondary}20`;
    }
  }};
  color: ${({ level }) => {
    switch (level) {
      case 'high':
        return '#059669'; // Emerald green - attractive but not red
      case 'medium':
        return '#D97706'; // Amber
      case 'low':
        return '#6B7280'; // Gray
      default:
        return theme.colors.textSecondary;
    }
  }};
  border: 1px solid
    ${({ level }) => {
      switch (level) {
        case 'high':
          return '#10B98140'; // Emerald green border
        case 'medium':
          return '#F59E0B40'; // Amber border
        case 'low':
          return '#6B728040'; // Gray border
        default:
          return `${theme.colors.textSecondary}40`;
      }
    }};
`;

const LoadingContainer = styled.div`
  display: flex;
  align-items: center;
  justify-content: center;
  gap: ${theme.spacing.md};
  padding: ${theme.spacing.xl};
  color: ${theme.colors.textSecondary};

  span {
    transition: opacity 0.5s ease-in-out;
    min-height: 1.5em;
    display: flex;
    align-items: center;
  }
`;

const LoadingSpinner = styled.div`
  width: 20px;
  height: 20px;
  border: 2px solid ${theme.colors.border};
  border-top: 2px solid ${theme.colors.primary};
  border-radius: 50%;
  animation: spin 1s linear infinite;

  @keyframes spin {
    0% {
      transform: rotate(0deg);
    }
    100% {
      transform: rotate(360deg);
    }
  }
`;

const ErrorContainer = styled.div`
  display: flex;
  align-items: center;
  justify-content: center;
  padding: ${theme.spacing['3xl']};
  color: ${theme.colors.loss};
`;

export const CoachInsight: React.FC<CoachInsightProps> = ({ portfolioId }) => {
  const [insights, setInsights] = useState<InsightData[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadingMessageIndex, setLoadingMessageIndex] = useState(0);
  const isLoadingRef = useRef(false);
  const loadingIntervalRef = useRef<NodeJS.Timeout | null>(null);

  // Progressive loading messages (same as commentary)
  const loadingMessages = [
    'Generating personalized insights...',
    'The Coach is analyzing your portfolio...',
    'Evaluating investment opportunities...',
    'Analyzing market performance and trends...',
    'Assessing risk metrics and allocation...',
    'Crafting actionable investment insights...',
    'Almost ready with your AI insights...',
  ];

  // Sort insights by confidence level: High -> Medium -> Low
  const sortInsightsByConfidence = useCallback((insights: InsightData[]): InsightData[] => {
    const confidenceOrder = { high: 0, medium: 1, low: 2 };
    return [...insights].sort((a, b) => {
      return confidenceOrder[a.confidence] - confidenceOrder[b.confidence];
    });
  }, []);

  const fetchInsights = useCallback(async () => {
    // Prevent duplicate calls
    if (isLoadingRef.current) {
      return;
    }

    try {
      isLoadingRef.current = true;
      setLoading(true);
      setError(null);

      // Start loading messages
      setLoadingMessageIndex(0);
      if (loadingIntervalRef.current) {
        clearInterval(loadingIntervalRef.current);
      }
      loadingIntervalRef.current = setInterval(() => {
        setLoadingMessageIndex(prevIndex => {
          const nextIndex = prevIndex + 1;
          return nextIndex >= loadingMessages.length ? loadingMessages.length - 1 : nextIndex;
        });
      }, 10000);

      // Fetch insights from the commentary API (now with retry and caching)
      const response = await getPortfolioCommentary({
        portfolioId,
        commentaryType: 'detailed',
      });

      if ((response.success || response.status === 'success') && response.data) {
        const rawInsights = response.data.commentary.insight || [];
        const sortedInsights = sortInsightsByConfidence(rawInsights);
        setInsights(sortedInsights);
      } else {
        throw new Error(response.error || 'Failed to fetch insights');
      }
    } catch (err) {
      setError('Failed to load AI insights');
      console.error('Error fetching AI insights:', err);
    } finally {
      setLoading(false);
      isLoadingRef.current = false;

      // Stop loading messages
      if (loadingIntervalRef.current) {
        clearInterval(loadingIntervalRef.current);
        loadingIntervalRef.current = null;
      }
    }
  }, [portfolioId, sortInsightsByConfidence, loadingMessages.length]);

  useEffect(() => {
    // Reset state when portfolio changes
    setInsights([]);
    setError(null);
    fetchInsights();
  }, [fetchInsights]);

  // Cleanup interval on unmount
  useEffect(() => {
    return () => {
      if (loadingIntervalRef.current) {
        clearInterval(loadingIntervalRef.current);
        loadingIntervalRef.current = null;
      }
    };
  }, []);

  const getInsightIcon = (category: string) => {
    switch (category) {
      case 'buy':
        return <TrendingUp size={16} />;
      case 'sell':
        return <TrendingDown size={16} />;
      case 'sizing':
        return <Target size={16} />;
      case 'market':
        return <BarChart3 size={16} />;
      default:
        return <Lightbulb size={16} />;
    }
  };

  const getInsightBadgeText = (category: string) => {
    switch (category) {
      case 'buy':
        return 'Buy Signal';
      case 'sell':
        return 'Sell Signal';
      case 'sizing':
        return 'Position Sizing';
      case 'market':
        return 'Market Insight';
      default:
        return 'Insight';
    }
  };

  if (loading) {
    return (
      <CoachContainer>
        <CoachHeader>
          <CoachTitle>
            <Brain size={24} />
            Coach's Insights
          </CoachTitle>
          <CoachSubtitle>
            AI-powered portfolio insights from your personal investment coach
          </CoachSubtitle>
        </CoachHeader>
        <LoadingContainer>
          <LoadingSpinner />
          <span>{loadingMessages[loadingMessageIndex]}</span>
        </LoadingContainer>
      </CoachContainer>
    );
  }

  if (error) {
    return (
      <CoachContainer>
        <CoachHeader>
          <CoachTitle>
            <Brain size={24} />
            Coach's Insights
          </CoachTitle>
          <CoachSubtitle>
            AI-powered portfolio insights from your personal investment coach
          </CoachSubtitle>
        </CoachHeader>
        <ErrorContainer>
          <div>
            <p>{error}</p>
            <p style={{ fontSize: theme.typography.sizes.sm, marginTop: theme.spacing.sm }}>
              Please try again later
            </p>
          </div>
        </ErrorContainer>
      </CoachContainer>
    );
  }

  return (
    <CoachContainer>
      <CoachHeader>
        <CoachTitle>
          <Brain size={24} />
          Coach's Insights
        </CoachTitle>
        <CoachSubtitle>
          AI-powered portfolio insights from your personal investment coach
        </CoachSubtitle>
      </CoachHeader>

      <InsightsGrid>
        {insights.map((insight, index) => (
          <InsightCard
            key={`${insight.category}-${insight.title}-${index}`}
            insightType={insight.category}
          >
            <InsightBadge insightType={insight.category}>
              {getInsightIcon(insight.category)}
              {getInsightBadgeText(insight.category)}
            </InsightBadge>

            <InsightTitle>{insight.title}</InsightTitle>
            <InsightDescription>{insight.description}</InsightDescription>

            <ConfidenceContainer>
              <ConfidenceLabel>Confidence:</ConfidenceLabel>
              <ConfidenceBadge level={insight.confidence}>{insight.confidence}</ConfidenceBadge>
            </ConfidenceContainer>
          </InsightCard>
        ))}
      </InsightsGrid>
    </CoachContainer>
  );
};
