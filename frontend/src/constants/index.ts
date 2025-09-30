/**
 * Global constants for the LLM Investing Coach frontend
 */

// Demo user and portfolio constants
export const DEMO_USER_ID = 'demo_1';
export const DEMO_PORTFOLIO_ID = 'demo_1_portfolio_1';
export const DEMO_SYNTHETIC_PORTFOLIO_ID = 'demo_1_equal_weight';
export const DEMO_BENCHMARK_ID = 'demo_1_equal_weight';

// Date range constants
export const DEFAULT_START_DATE = '2020-01-01';
export const DEFAULT_END_DATE = '2025-06-30';

// API endpoints
export const API_ENDPOINTS = {
  // Portfolio endpoints
  PORTFOLIO: '/portfolios',

  // Synthetic portfolio endpoints
  SYNTHETIC: '/synthetic',

  // Market data endpoints
  MARKET_DATA: '/market',

  // Position endpoints
  POSITIONS: '/positions',

  // AI Coach endpoints
  LLM: '/llm',
} as const;

// API actions
export const API_ACTIONS = {
  // Portfolio actions
  GET_LATEST_PORTFOLIO: 'get_latest_portfolio',
  GET_PORTFOLIO_SNAPSHOTS: 'get_portfolio_snapshots',

  // Synthetic portfolio actions
  GET_SYNTHETIC_PORTFOLIO_SNAPSHOTS: 'get_synthetic_portfolio_snapshots',
  GET_SYNTHETIC_PORTFOLIOS: 'get_synthetic_portfolios',

  // Market data actions
  GET_MARKET_DATA: 'get_market_data',
  GET_CURRENT_PRICES: 'get_current_prices',
  GET_HISTORICAL_DATA: 'get_historical_data',

  // AI Coach actions
  PORTFOLIO_COMMENT: 'portfolio_comment',

  // Health checks
  HEALTH_CHECK: 'health_check',
} as const;

// Chart configuration
export const CHART_CONFIG = {
  DEFAULT_HEIGHT: 400,
  DEFAULT_COLORS: {
    PRIMARY: '#2563eb',
    SECONDARY: '#dc2626',
    SUCCESS: '#16a34a',
    WARNING: '#ca8a04',
    MUTED: '#6b7280',
  },
} as const;

// Performance metrics
export const PERFORMANCE_METRICS = {
  DECIMAL_PLACES: 4,
  PERCENTAGE_DECIMAL_PLACES: 2,
} as const;
