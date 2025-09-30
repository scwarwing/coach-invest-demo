/**
 * Portfolio API service functions
 */

import {
  DEMO_PORTFOLIO_ID,
  API_ENDPOINTS,
  API_ACTIONS,
  DEFAULT_START_DATE,
  DEFAULT_END_DATE,
} from '../constants';

import api from './api';

export interface Portfolio {
  portfolio_id: string;
  user_id: string;
  name: string;
  description: string;
  cash_balance: number;
  total_market_value: number;
  total_invested: number;
  daily_return: number;
  cumulative_return: number;
  tickers: string[];
  position_weights: Record<string, number>;
  position_active_weights: Record<string, number>;
  number_of_positions: number;
  last_updated: string;

  // Active weight analytics
  synthetic_portfolio_id?: string;
  active_weight: number;
  tracking_error: number;
  information_ratio: number;
  active_cumulative_return: number;

  // Gain/loss tracking
  realized_gains: number;
  realized_losses: number;
  unrealized_gains: number;
  unrealized_losses: number;
  realized_gain_loss: number;
  unrealized_gain_loss: number;
  total_gain_loss: number;

  // Overweight/underweight metrics
  overweight_total_market_value: number;
  overweight_realized_gains: number;
  overweight_realized_losses: number;
  overweight_unrealized_gains: number;
  overweight_unrealized_losses: number;
  overweight_daily_return: number;
  overweight_cumulative_return: number;

  underweight_total_market_value: number;
  underweight_realized_gains: number;
  underweight_realized_losses: number;
  underweight_unrealized_gains: number;
  underweight_unrealized_losses: number;
  underweight_daily_return: number;
  underweight_cumulative_return: number;
}

export interface PortfolioSnapshot {
  portfolio_id: string;
  trading_date: string;
  daily_return: number;
  cumulative_return: number;
  total_market_value: number;
  cash_balance: number;
  position_weights: Record<string, number>;
  number_of_positions: number;
}

/**
 * Get the latest portfolio data
 */
export const getLatestPortfolio = async (
  portfolioId: string = DEMO_PORTFOLIO_ID
): Promise<Portfolio> => {
  try {
    const response = await api.get(API_ENDPOINTS.PORTFOLIO, {
      params: {
        action: API_ACTIONS.GET_LATEST_PORTFOLIO,
        portfolio_id: portfolioId,
      },
    });

    if (response.data.success) {
      return response.data.data;
    } else {
      throw new Error(response.data.message || 'Failed to fetch portfolio');
    }
  } catch (error) {
    console.error('Error fetching latest portfolio:', error);
    throw error;
  }
};

/**
 * Get portfolio snapshots (time series data)
 */
export const getPortfolioSnapshots = async (
  portfolioId: string = DEMO_PORTFOLIO_ID,
  startDate: string = DEFAULT_START_DATE,
  endDate: string = DEFAULT_END_DATE,
  limit?: number
): Promise<PortfolioSnapshot[]> => {
  try {
    const params: {
      action: string;
      portfolio_id: string;
      start_date: string;
      end_date: string;
      limit?: number;
    } = {
      action: API_ACTIONS.GET_PORTFOLIO_SNAPSHOTS,
      portfolio_id: portfolioId,
      start_date: startDate,
      end_date: endDate,
    };

    if (limit) {
      params.limit = limit;
    }

    const response = await api.get(API_ENDPOINTS.PORTFOLIO, { params });

    if (response.data.success) {
      return response.data.data.snapshots || [];
    } else {
      throw new Error(response.data.message || 'Failed to fetch portfolio snapshots');
    }
  } catch (error) {
    console.error('Error fetching portfolio snapshots:', error);
    throw error;
  }
};

/**
 * Get portfolio health check
 */
export const getPortfolioHealth = async (): Promise<{ status: string; message: string }> => {
  try {
    const response = await api.get(API_ENDPOINTS.PORTFOLIO, {
      params: {
        action: API_ACTIONS.HEALTH_CHECK,
      },
    });

    return response.data;
  } catch (error) {
    console.error('Error checking portfolio service health:', error);
    throw error;
  }
};
