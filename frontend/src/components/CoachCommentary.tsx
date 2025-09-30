import { MessageSquare, AlertCircle } from 'lucide-react';
import React, { useState, useEffect, useRef } from 'react';
import styled from 'styled-components';

import { getPortfolioCommentary, parseCommentaryText } from '../services/commentaryService';
import { theme } from '../theme';

interface CoachCommentaryProps {
  portfolioId: string;
}

const CommentaryWrapper = styled.div`
  display: flex;
  flex-direction: column;
`;

const CommentaryHeader = styled.div`
  display: flex;
  align-items: center;
  gap: ${theme.spacing.md};
  margin-bottom: ${theme.spacing.lg};
`;

const CommentaryContainer = styled.div`
  background: ${theme.colors.cardBackground};
  border-radius: ${theme.spacing.lg};
  padding: ${theme.spacing.xl};
  border: 1px solid ${theme.colors.border};
  box-shadow: ${theme.shadows.sm};
`;

const CommentaryIcon = styled.div`
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: linear-gradient(135deg, ${theme.colors.primary} 0%, ${theme.colors.primaryDark} 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  color: white;
`;

const CommentaryTitle = styled.h3`
  font-size: ${theme.typography.sizes.xl};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
  margin: 0;
`;

const CommentarySubtitle = styled.p`
  font-size: ${theme.typography.sizes.sm};
  color: ${theme.colors.textSecondary};
  margin: 0;
`;

const CommentaryContent = styled.div`
  line-height: 1.6;
`;

const CommentaryText = styled.div`
  font-size: ${theme.typography.sizes.base};
  color: ${theme.colors.textPrimary};

  ul {
    margin: ${theme.spacing.md} 0;
    padding-left: ${theme.spacing.lg};
    list-style-type: disc;
    list-style-position: outside;
  }

  li {
    margin-bottom: ${theme.spacing.sm};
    position: relative;
    display: list-item;

    &::marker {
      color: ${theme.colors.primary};
      font-size: 1.2em;
    }
  }

  p {
    margin-bottom: ${theme.spacing.md};
  }

  strong {
    color: ${theme.colors.textPrimary};
    font-weight: ${theme.typography.weights.semibold};
  }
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
  gap: ${theme.spacing.md};
  padding: ${theme.spacing.lg};
  background: ${theme.colors.backgroundSecondary};
  border: 1px solid ${theme.colors.error};
  border-radius: ${theme.spacing.md};
  color: ${theme.colors.error};
`;

const RetryButton = styled.button`
  background: ${theme.colors.primary};
  color: white;
  border: none;
  padding: ${theme.spacing.sm} ${theme.spacing.md};
  border-radius: ${theme.spacing.sm};
  font-size: ${theme.typography.sizes.sm};
  cursor: pointer;
  transition: background-color 0.2s ease;

  &:hover {
    background: ${theme.colors.primaryDark};
  }
`;

export const CoachCommentary: React.FC<CoachCommentaryProps> = ({ portfolioId }) => {
  const [commentary, setCommentary] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadingMessageIndex, setLoadingMessageIndex] = useState(0);
  const isLoadingRef = useRef(false);
  const loadingIntervalRef = useRef<NodeJS.Timeout | null>(null);

  // Progressive loading messages
  const loadingMessages = [
    'Generating personalized commentary...',
    'The Coach is digesting all the portfolio data now...',
    'Reading your holding data, there are quite a lot...',
    'Analyzing market performance and sector allocation...',
    'Evaluating risk metrics and diversification...',
    'Crafting professional investment insights...',
    'Almost ready with your personalized commentary...',
  ];

  const startLoadingMessages = () => {
    setLoadingMessageIndex(0);
    loadingIntervalRef.current = setInterval(() => {
      setLoadingMessageIndex(prevIndex => {
        const nextIndex = prevIndex + 1;
        return nextIndex >= loadingMessages.length ? loadingMessages.length - 1 : nextIndex;
      });
    }, 10000); // Update every 10 seconds
  };

  const stopLoadingMessages = () => {
    if (loadingIntervalRef.current) {
      clearInterval(loadingIntervalRef.current);
      loadingIntervalRef.current = null;
    }
  };

  const fetchCommentary = async () => {
    // Prevent duplicate calls
    if (isLoadingRef.current) {
      return;
    }

    try {
      isLoadingRef.current = true;
      setLoading(true);
      setError(null);
      startLoadingMessages();

      const response = await getPortfolioCommentary({
        portfolioId,
        commentaryType: 'detailed',
      });

      if ((response.success || response.status === 'success') && response.data) {
        setCommentary(response.data.commentary.comment);
      } else {
        throw new Error(response.error || 'Failed to fetch commentary');
      }
    } catch (err: unknown) {
      console.error('Error fetching commentary:', err);
      setError(err instanceof Error ? err.message : 'Failed to load coach commentary');
    } finally {
      setLoading(false);
      isLoadingRef.current = false;
      stopLoadingMessages();
    }
  };

  useEffect(() => {
    // Reset state when portfolio changes
    setCommentary(null);
    setError(null);
    fetchCommentary();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [portfolioId]); // Only depend on portfolioId to prevent duplicate calls

  // Cleanup interval on unmount
  useEffect(() => {
    return () => {
      stopLoadingMessages();
    };
  }, []);

  if (loading) {
    return (
      <CommentaryWrapper>
        <CommentaryHeader>
          <CommentaryIcon>
            <MessageSquare size={20} />
          </CommentaryIcon>
          <div>
            <CommentaryTitle>Coach's Daily Commentary</CommentaryTitle>
            <CommentarySubtitle>Customized portfolio analysis by AI</CommentarySubtitle>
          </div>
        </CommentaryHeader>
        <CommentaryContainer>
          <LoadingContainer>
            <LoadingSpinner />
            <span>{loadingMessages[loadingMessageIndex]}</span>
          </LoadingContainer>
        </CommentaryContainer>
      </CommentaryWrapper>
    );
  }

  if (error) {
    return (
      <CommentaryWrapper>
        <CommentaryHeader>
          <CommentaryIcon>
            <AlertCircle size={20} />
          </CommentaryIcon>
          <div>
            <CommentaryTitle>Coach's Daily Commentary</CommentaryTitle>
            <CommentarySubtitle>Customized portfolio analysis by AI</CommentarySubtitle>
          </div>
        </CommentaryHeader>
        <CommentaryContainer>
          <ErrorContainer>
            <AlertCircle size={20} />
            <div>
              <div>Failed to load commentary: {error}</div>
              <RetryButton onClick={fetchCommentary} style={{ marginTop: theme.spacing.sm }}>
                Try Again
              </RetryButton>
            </div>
          </ErrorContainer>
        </CommentaryContainer>
      </CommentaryWrapper>
    );
  }

  return (
    <CommentaryWrapper>
      <CommentaryHeader>
        <CommentaryIcon>
          <MessageSquare size={20} />
        </CommentaryIcon>
        <div>
          <CommentaryTitle>Coach's Daily Commentary</CommentaryTitle>
          <CommentarySubtitle>Customized portfolio analysis by AI</CommentarySubtitle>
        </div>
      </CommentaryHeader>

      <CommentaryContainer>
        <CommentaryContent>
          <CommentaryText
            dangerouslySetInnerHTML={{
              __html: commentary ? parseCommentaryText(commentary) : '',
            }}
          />
        </CommentaryContent>
      </CommentaryContainer>
    </CommentaryWrapper>
  );
};
