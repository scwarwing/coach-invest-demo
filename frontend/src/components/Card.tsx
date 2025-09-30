import React from 'react';
import styled from 'styled-components';

import { theme } from '../theme';

interface CardProps {
  children: React.ReactNode;
  padding?: 'sm' | 'md' | 'lg' | 'xl';
  hover?: boolean;
  onClick?: () => void;
  className?: string;
}

const StyledCard = styled.div<{ padding: string; hover: boolean; clickable: boolean }>`
  background-color: ${theme.colors.cardBackground};
  border-radius: ${theme.borderRadius.lg};
  border: 1px solid ${theme.colors.border};
  padding: ${({ padding }) => {
    switch (padding) {
      case 'sm':
        return theme.spacing.md;
      case 'md':
        return theme.spacing.lg;
      case 'lg':
        return theme.spacing.xl;
      case 'xl':
        return theme.spacing['2xl'];
      default:
        return theme.spacing.lg;
    }
  }};
  transition: all 0.2s ease;
  cursor: ${({ clickable }) => (clickable ? 'pointer' : 'default')};

  ${({ hover }) =>
    hover &&
    `
    &:hover {
      background-color: ${theme.colors.cardHover};
      border-color: ${theme.colors.borderLight};
      transform: translateY(-1px);
      box-shadow: ${theme.shadows.md};
    }
  `}
`;

export const Card: React.FC<CardProps> = ({
  children,
  padding = 'md',
  hover = false,
  onClick,
  className,
}) => {
  return (
    <StyledCard
      padding={padding}
      hover={hover}
      clickable={!!onClick}
      onClick={onClick}
      className={className}
    >
      {children}
    </StyledCard>
  );
};
