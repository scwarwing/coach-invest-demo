import React from 'react';
import styled from 'styled-components';

import { theme } from '../theme';

interface ButtonProps {
  children: React.ReactNode;
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  size?: 'sm' | 'md' | 'lg';
  fullWidth?: boolean;
  disabled?: boolean;
  loading?: boolean;
  onClick?: () => void;
  type?: 'button' | 'submit' | 'reset';
  className?: string;
}

const StyledButton = styled.button<{
  variant: string;
  size: string;
  fullWidth: boolean;
  loading: boolean;
}>`
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: ${theme.spacing.sm};
  border-radius: ${theme.borderRadius.lg};
  font-weight: ${theme.typography.weights.medium};
  transition: all 0.2s ease;
  position: relative;
  white-space: nowrap;

  width: ${({ fullWidth }) => (fullWidth ? '100%' : 'auto')};

  ${({ size }) => {
    switch (size) {
      case 'sm':
        return `
          height: 36px;
          padding: 0 ${theme.spacing.lg};
          font-size: ${theme.typography.sizes.sm};
        `;
      case 'md':
        return `
          height: 44px;
          padding: 0 ${theme.spacing.xl};
          font-size: ${theme.typography.sizes.base};
        `;
      case 'lg':
        return `
          height: 52px;
          padding: 0 ${theme.spacing['2xl']};
          font-size: ${theme.typography.sizes.lg};
        `;
      default:
        return `
          height: 44px;
          padding: 0 ${theme.spacing.xl};
          font-size: ${theme.typography.sizes.base};
        `;
    }
  }}

  ${({ variant }) => {
    switch (variant) {
      case 'primary':
        return `
          background-color: ${theme.colors.primary};
          color: ${theme.colors.background};
          border: 1px solid ${theme.colors.primary};
          
          &:hover:not(:disabled) {
            background-color: ${theme.colors.primaryDark};
            border-color: ${theme.colors.primaryDark};
            transform: translateY(-1px);
            box-shadow: ${theme.shadows.md};
          }
          
          &:active:not(:disabled) {
            transform: translateY(0);
            box-shadow: ${theme.shadows.sm};
          }
        `;
      case 'secondary':
        return `
          background-color: ${theme.colors.backgroundTertiary};
          color: ${theme.colors.textPrimary};
          border: 1px solid ${theme.colors.border};
          
          &:hover:not(:disabled) {
            background-color: ${theme.colors.borderLight};
            border-color: ${theme.colors.borderLight};
          }
        `;
      case 'ghost':
        return `
          background-color: transparent;
          color: ${theme.colors.textSecondary};
          border: 1px solid transparent;
          
          &:hover:not(:disabled) {
            background-color: ${theme.colors.backgroundTertiary};
            color: ${theme.colors.textPrimary};
          }
        `;
      case 'danger':
        return `
          background-color: ${theme.colors.error};
          color: ${theme.colors.textPrimary};
          border: 1px solid ${theme.colors.error};
          
          &:hover:not(:disabled) {
            background-color: #E04424;
            border-color: #E04424;
          }
        `;
      default:
        return `
          background-color: ${theme.colors.primary};
          color: ${theme.colors.background};
          border: 1px solid ${theme.colors.primary};
          
          &:hover:not(:disabled) {
            background-color: ${theme.colors.primaryDark};
            border-color: ${theme.colors.primaryDark};
          }
        `;
    }
  }}
  
  &:disabled {
    opacity: 0.6;
    cursor: not-allowed;
    transform: none !important;
    box-shadow: none !important;
  }

  ${({ loading }) =>
    loading &&
    `
    cursor: not-allowed;
    
    &::before {
      content: '';
      position: absolute;
      width: 16px;
      height: 16px;
      border: 2px solid transparent;
      border-top: 2px solid currentColor;
      border-radius: 50%;
      animation: spin 1s linear infinite;
    }
    
    @keyframes spin {
      0% { transform: rotate(0deg); }
      100% { transform: rotate(360deg); }
    }
  `}
`;

const ButtonText = styled.span<{ loading: boolean }>`
  opacity: ${({ loading }) => (loading ? 0 : 1)};
`;

export const Button: React.FC<ButtonProps> = ({
  children,
  variant = 'primary',
  size = 'md',
  fullWidth = false,
  disabled = false,
  loading = false,
  onClick,
  type = 'button',
  className,
  ...props
}) => {
  return (
    <StyledButton
      variant={variant}
      size={size}
      fullWidth={fullWidth}
      loading={loading}
      disabled={disabled || loading}
      onClick={onClick}
      type={type}
      className={className}
      {...props}
    >
      <ButtonText loading={loading}>{children}</ButtonText>
    </StyledButton>
  );
};
