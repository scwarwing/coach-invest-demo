import {
  MessageCircle,
  Send,
  X,
  TrendingUp,
  TrendingDown,
  Target,
  BarChart3,
  Lightbulb,
} from 'lucide-react';
import React, { useState } from 'react';
import styled from 'styled-components';

import { DEMO_PORTFOLIO_ID } from '../constants';
import { consultTransaction, ConsultationResponse } from '../services/consultationService';
import { theme } from '../theme';

interface ConsultCoachProps {
  portfolioId: string;
}

const ConsultWrapper = styled.div`
  display: flex;
  flex-direction: column;
  height: fit-content;
`;

const ConsultHeader = styled.div`
  margin-bottom: ${theme.spacing.lg};
`;

const ConsultTitle = styled.h2`
  font-size: ${theme.typography.sizes.xl};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
  display: flex;
  align-items: center;
  gap: ${theme.spacing.sm};
  margin-bottom: ${theme.spacing.xs};
`;

const ConsultSubtitle = styled.p`
  font-size: ${theme.typography.sizes.sm};
  color: ${theme.colors.textSecondary};
  margin: 0;
`;

const ConsultContainer = styled.div`
  background: ${theme.colors.cardBackground};
  border-radius: ${theme.spacing.lg};
  padding: ${theme.spacing.xl};
  border: 1px solid ${theme.colors.border};
  box-shadow: ${theme.shadows.sm};
  display: flex;
  flex-direction: column;
`;

const FormContainer = styled.form`
  display: flex;
  flex-direction: column;
  gap: ${theme.spacing.md};
`;

const FormGroup = styled.div`
  display: flex;
  flex-direction: column;
  gap: ${theme.spacing.xs};
`;

const Label = styled.label`
  font-size: ${theme.typography.sizes.sm};
  font-weight: ${theme.typography.weights.medium};
  color: ${theme.colors.textPrimary};
`;

const ToggleContainer = styled.div`
  display: flex;
  border-radius: ${theme.borderRadius.md};
  overflow: hidden;
  border: 1px solid ${theme.colors.border};
`;

const ToggleButton = styled.button<{ active: boolean; transactionType: 'buy' | 'sell' }>`
  flex: 1;
  padding: ${theme.spacing.sm} ${theme.spacing.md};
  border: none;
  background: ${({ active, transactionType }) => {
    if (active) {
      return transactionType === 'buy' ? theme.colors.gain : theme.colors.loss;
    }
    return theme.colors.cardBackground;
  }};
  color: ${({ active }) => (active ? 'white' : theme.colors.textSecondary)};
  font-size: ${theme.typography.sizes.sm};
  font-weight: ${theme.typography.weights.medium};
  cursor: pointer;
  transition: all 0.2s ease;

  &:hover {
    background: ${({ active, transactionType }) => {
      if (active) {
        return transactionType === 'buy' ? theme.colors.gain : theme.colors.loss;
      }
      return theme.colors.cardHover;
    }};
  }

  &:first-child {
    border-right: 1px solid ${theme.colors.border};
  }
`;

const Input = styled.input`
  padding: ${theme.spacing.sm} ${theme.spacing.md};
  border: 1px solid ${theme.colors.border};
  border-radius: ${theme.borderRadius.md};
  background: ${theme.colors.cardBackground};
  color: ${theme.colors.textPrimary};
  font-size: ${theme.typography.sizes.sm};
  transition: border-color 0.2s ease;

  &:focus {
    outline: none;
    border-color: ${theme.colors.primary};
  }

  &::placeholder {
    color: ${theme.colors.textMuted};
  }
`;

const NumberInput = styled(Input)`
  &::-webkit-outer-spin-button,
  &::-webkit-inner-spin-button {
    -webkit-appearance: none;
    margin: 0;
  }

  &[type='number'] {
    -moz-appearance: textfield;
  }
`;

const SubmitButton = styled.button`
  display: flex;
  align-items: center;
  justify-content: center;
  gap: ${theme.spacing.sm};
  padding: ${theme.spacing.md} ${theme.spacing.lg};
  background: ${theme.colors.primary};
  color: white;
  border: none;
  border-radius: ${theme.borderRadius.md};
  font-size: ${theme.typography.sizes.sm};
  font-weight: ${theme.typography.weights.medium};
  cursor: pointer;
  transition: all 0.2s ease;
  margin-top: ${theme.spacing.sm};

  &:hover:not(:disabled) {
    background: ${theme.colors.primaryDark};
    transform: translateY(-1px);
  }

  &:disabled {
    background: ${theme.colors.textMuted};
    cursor: not-allowed;
    transform: none;
  }
`;

// Dialog styles
const DialogOverlay = styled.div<{ isOpen: boolean }>`
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.7);
  display: ${({ isOpen }) => (isOpen ? 'flex' : 'none')};
  align-items: center;
  justify-content: center;
  z-index: 1000;
  padding: ${theme.spacing.lg};
`;

const DialogContent = styled.div`
  background: ${theme.colors.cardBackground};
  border-radius: ${theme.borderRadius.lg};
  padding: ${theme.spacing.xl};
  border: 1px solid ${theme.colors.border};
  box-shadow: ${theme.shadows.xl};
  max-width: 600px;
  width: 100%;
  max-height: 80vh;
  overflow-y: auto;
  position: relative;
`;

const DialogHeader = styled.div`
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: ${theme.spacing.lg};
`;

const DialogTitle = styled.h3`
  font-size: ${theme.typography.sizes.xl};
  font-weight: ${theme.typography.weights.semibold};
  color: ${theme.colors.textPrimary};
  margin: 0;
`;

const CloseButton = styled.button`
  background: none;
  border: none;
  color: ${theme.colors.textSecondary};
  cursor: pointer;
  padding: ${theme.spacing.xs};
  border-radius: ${theme.borderRadius.sm};
  transition: all 0.2s ease;

  &:hover {
    background: ${theme.colors.backgroundSecondary};
    color: ${theme.colors.textPrimary};
  }
`;

const LoadingContainer = styled.div`
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: ${theme.spacing.lg};
  padding: ${theme.spacing.xl};
  text-align: center;
`;

const LoadingSpinner = styled.div`
  width: 40px;
  height: 40px;
  border: 3px solid ${theme.colors.border};
  border-top: 3px solid ${theme.colors.primary};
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

const LoadingText = styled.p`
  font-size: ${theme.typography.sizes.base};
  color: ${theme.colors.textSecondary};
  margin: 0;
`;

// Response styles (similar to CoachInsight)
const ResponseContainer = styled.div`
  display: flex;
  flex-direction: column;
  gap: ${theme.spacing.lg};
`;

const CategoryBadge = styled.div<{ $category: string }>`
  display: inline-flex;
  align-items: center;
  gap: ${theme.spacing.xs};
  padding: ${theme.spacing.xs} ${theme.spacing.sm};
  border-radius: ${theme.borderRadius.sm};
  font-size: ${theme.typography.sizes.xs};
  font-weight: ${theme.typography.weights.semibold};
  text-transform: uppercase;
  letter-spacing: 0.5px;
  width: fit-content;
  background: ${({ $category }) => {
    switch ($category.toLowerCase()) {
      case 'buy':
      case 'bullish':
        return `${theme.colors.gain}20`;
      case 'sell':
      case 'bearish':
        return `${theme.colors.loss}20`;
      case 'prudent':
      case 'caution':
        return `${theme.colors.warning}20`;
      case 'neutral':
        return `${theme.colors.neutral}20`;
      default:
        return `${theme.colors.primary}20`;
    }
  }};
  color: ${({ $category }) => {
    switch ($category.toLowerCase()) {
      case 'buy':
      case 'bullish':
        return theme.colors.gain;
      case 'sell':
      case 'bearish':
        return theme.colors.loss;
      case 'prudent':
      case 'caution':
        return theme.colors.warning;
      case 'neutral':
        return theme.colors.neutral;
      default:
        return theme.colors.primary;
    }
  }};
`;

const ResponseDescription = styled.div`
  font-size: ${theme.typography.sizes.base};
  color: ${theme.colors.textPrimary};
  line-height: 1.6;
  margin: ${theme.spacing.md} 0;
`;

const ConfidenceContainer = styled.div`
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: ${theme.spacing.sm};
  margin-top: ${theme.spacing.md};
  padding-top: ${theme.spacing.sm};
  border-top: 1px solid ${theme.colors.border};
`;

const ConfidenceLabel = styled.span`
  font-size: ${theme.typography.sizes.xs};
  color: ${theme.colors.textMuted};
  font-weight: ${theme.typography.weights.medium};
`;

const ConfidenceBadge = styled.span<{ $level: 'high' | 'medium' | 'low' }>`
  padding: ${theme.spacing.xs} ${theme.spacing.sm};
  border-radius: ${theme.borderRadius.sm};
  font-size: ${theme.typography.sizes.xs};
  font-weight: ${theme.typography.weights.semibold};
  text-transform: uppercase;
  letter-spacing: 0.5px;
  background: ${({ $level }) => {
    switch ($level) {
      case 'high':
        return '#10B98120';
      case 'medium':
        return '#F59E0B20';
      case 'low':
        return '#6B728020';
      default:
        return `${theme.colors.textSecondary}20`;
    }
  }};
  color: ${({ $level }) => {
    switch ($level) {
      case 'high':
        return '#059669';
      case 'medium':
        return '#D97706';
      case 'low':
        return '#6B7280';
      default:
        return theme.colors.textSecondary;
    }
  }};
  border: 1px solid
    ${({ $level }) => {
      switch ($level) {
        case 'high':
          return '#10B98140';
        case 'medium':
          return '#F59E0B40';
        case 'low':
          return '#6B728040';
        default:
          return `${theme.colors.textSecondary}40`;
      }
    }};
`;

export const ConsultCoach: React.FC<ConsultCoachProps> = ({ portfolioId: _portfolioId }) => {
  const [transactionType, setTransactionType] = useState<'buy' | 'sell'>('buy');
  const [ticker, setTicker] = useState('');
  const [shares, setShares] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showDialog, setShowDialog] = useState(false);
  const [consultationResponse, setConsultationResponse] = useState<ConsultationResponse | null>(
    null
  );
  const [error, setError] = useState<string | null>(null);

  const handleSharesChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;

    // Allow empty string for clearing the field
    if (value === '') {
      setShares('');
      return;
    }

    // Only allow positive integers (no decimals, no leading zeros except for single 0)
    const integerRegex = /^[1-9]\d*$/;
    if (integerRegex.test(value)) {
      setShares(value);
    }
    // If input doesn't match, don't update state (effectively blocks the input)
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    const sharesNum = parseInt(shares);
    if (!ticker.trim() || !shares.trim() || isNaN(sharesNum) || sharesNum <= 0) {
      return;
    }

    setIsSubmitting(true);
    setShowDialog(true);
    setError(null);
    setConsultationResponse(null);

    try {
      const response = await consultTransaction({
        portfolio_id: DEMO_PORTFOLIO_ID,
        transaction_type: transactionType,
        ticker: ticker.toUpperCase(),
        shares: sharesNum,
      });

      if (response.status === 'success' && response.data) {
        setConsultationResponse(response.data.consult);
        // Reset form after successful submission
        setTicker('');
        setShares('');
      } else {
        setError(response.error || 'Failed to get consultation');
      }
    } catch (error) {
      console.error('Error consulting coach:', error);
      setError('Failed to consult coach. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const closeDialog = () => {
    setShowDialog(false);
    setConsultationResponse(null);
    setError(null);
  };

  const getCategoryIcon = (category: string) => {
    switch (category.toLowerCase()) {
      case 'buy':
      case 'bullish':
        return <TrendingUp size={16} />;
      case 'sell':
      case 'bearish':
        return <TrendingDown size={16} />;
      case 'prudent':
      case 'caution':
        return <Target size={16} />;
      case 'neutral':
        return <BarChart3 size={16} />;
      default:
        return <Lightbulb size={16} />;
    }
  };

  const isFormValid =
    ticker.trim() && shares.trim() && !isNaN(parseInt(shares)) && parseInt(shares) > 0;

  return (
    <ConsultWrapper>
      <ConsultHeader>
        <ConsultTitle>
          <MessageCircle size={20} />
          Consult Coach
        </ConsultTitle>
        <ConsultSubtitle>Ask Coach on your transaction proposal</ConsultSubtitle>
      </ConsultHeader>

      <ConsultContainer>
        <FormContainer onSubmit={handleSubmit}>
          <FormGroup>
            <Label>Transaction Type</Label>
            <ToggleContainer>
              <ToggleButton
                type='button'
                active={transactionType === 'buy'}
                onClick={() => setTransactionType('buy')}
                transactionType='buy'
              >
                Buy
              </ToggleButton>
              <ToggleButton
                type='button'
                active={transactionType === 'sell'}
                onClick={() => setTransactionType('sell')}
                transactionType='sell'
              >
                Sell
              </ToggleButton>
            </ToggleContainer>
          </FormGroup>

          <FormGroup>
            <Label htmlFor='ticker'>Ticker</Label>
            <Input
              id='ticker'
              type='text'
              placeholder='e.g., AAPL, MSFT, GOOGL'
              value={ticker}
              onChange={e => setTicker(e.target.value.toUpperCase())}
              maxLength={10}
            />
          </FormGroup>

          <FormGroup>
            <Label htmlFor='shares'>Number of Shares</Label>
            <NumberInput
              id='shares'
              type='number'
              placeholder='e.g., 100'
              value={shares}
              onChange={handleSharesChange}
              min='1'
              step='1'
            />
          </FormGroup>

          <SubmitButton type='submit' disabled={!isFormValid || isSubmitting}>
            <Send size={16} />
            {isSubmitting ? 'Asking...' : 'Ask'}
          </SubmitButton>
        </FormContainer>
      </ConsultContainer>

      {/* Consultation Dialog */}
      <DialogOverlay isOpen={showDialog}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Coach's Consultation</DialogTitle>
            <CloseButton onClick={closeDialog}>
              <X size={20} />
            </CloseButton>
          </DialogHeader>

          {isSubmitting && (
            <LoadingContainer>
              <LoadingSpinner />
              <LoadingText>Processing your request...</LoadingText>
              <LoadingText
                style={{ fontSize: theme.typography.sizes.sm, color: theme.colors.textMuted }}
              >
                The Coach is analyzing your {transactionType} request for {shares} shares of{' '}
                {ticker.toUpperCase()}
              </LoadingText>
            </LoadingContainer>
          )}

          {error && (
            <ResponseContainer>
              <div
                style={{ color: theme.colors.loss, textAlign: 'center', padding: theme.spacing.lg }}
              >
                <p>{error}</p>
              </div>
            </ResponseContainer>
          )}

          {consultationResponse && (
            <ResponseContainer>
              <CategoryBadge $category={consultationResponse.category}>
                {getCategoryIcon(consultationResponse.category)}
                {consultationResponse.category}
              </CategoryBadge>

              <ResponseDescription>{consultationResponse.description}</ResponseDescription>

              <ConfidenceContainer>
                <ConfidenceLabel>Confidence:</ConfidenceLabel>
                <ConfidenceBadge $level={consultationResponse.confidence}>
                  {consultationResponse.confidence}
                </ConfidenceBadge>
              </ConfidenceContainer>
            </ResponseContainer>
          )}
        </DialogContent>
      </DialogOverlay>
    </ConsultWrapper>
  );
};
