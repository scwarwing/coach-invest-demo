/**
 * Synthetic Portfolio API service functions
 */

import {
  DEMO_USER_ID,
  DEMO_PORTFOLIO_ID,
  DEMO_SYNTHETIC_PORTFOLIO_ID,
  API_ENDPOINTS,
  API_ACTIONS,
  DEFAULT_START_DATE,
  DEFAULT_END_DATE,
} from '../constants';

import api from './api';

export interface SyntheticPortfolioSnapshot {
  synthetic_portfolio_id: string;
  trading_date: string;
  daily_return: number;
  cumulative_return: number;
  target_position_weights: Record<string, number>;
  volatility: number;
  number_of_positions: number;
}

export interface SyntheticPortfolio {
  synthetic_portfolio_id: string;
  portfolio_id: string;
  user_id: string;
  creation_method: string;
  target_allocations: Record<string, number>;
  description: string;
  strategy_rationale?: string;
  created_date: string;
  number_of_positions: number;
  tickers: string[];
}

/**
 * Get synthetic portfolio snapshots (benchmark time series data)
 */
export const getSyntheticPortfolioSnapshots = async (
  userId: string = DEMO_USER_ID,
  portfolioId: string = DEMO_PORTFOLIO_ID,
  startDate: string = DEFAULT_START_DATE,
  endDate: string = DEFAULT_END_DATE,
  limit?: number
): Promise<SyntheticPortfolioSnapshot[]> => {
  try {
    const params: {
      action: string;
      user_id: string;
      portfolio_id: string;
      start_date: string;
      end_date: string;
      limit?: number;
    } = {
      action: API_ACTIONS.GET_SYNTHETIC_PORTFOLIO_SNAPSHOTS,
      user_id: userId,
      portfolio_id: portfolioId,
      start_date: startDate,
      end_date: endDate,
    };

    if (limit) {
      params.limit = limit;
    }

    const response = await api.get(API_ENDPOINTS.SYNTHETIC, { params });

    if (response.data.success) {
      return response.data.data.all_snapshots || [];
    } else {
      throw new Error(response.data.message || 'Failed to fetch synthetic portfolio snapshots');
    }
  } catch (error) {
    console.error('Error fetching synthetic portfolio snapshots:', error);
    throw error;
  }
};

/**
 * Get synthetic portfolios list
 */
export const getSyntheticPortfolios = async (
  userId: string = DEMO_USER_ID,
  portfolioId?: string
): Promise<SyntheticPortfolio[]> => {
  try {
    const params: {
      action: string;
      user_id: string;
      portfolio_id?: string;
    } = {
      action: API_ACTIONS.GET_SYNTHETIC_PORTFOLIOS,
      user_id: userId,
    };

    if (portfolioId) {
      params.portfolio_id = portfolioId;
    }

    const response = await api.get(API_ENDPOINTS.SYNTHETIC, { params });

    if (response.data.success) {
      return response.data.data.portfolios || [];
    } else {
      throw new Error(response.data.message || 'Failed to fetch synthetic portfolios');
    }
  } catch (error) {
    console.error('Error fetching synthetic portfolios:', error);
    throw error;
  }
};

/**
 * Get specific synthetic portfolio snapshots by synthetic portfolio ID
 */
export const getSpecificSyntheticPortfolioSnapshots = async (
  syntheticPortfolioId: string = DEMO_SYNTHETIC_PORTFOLIO_ID,
  startDate: string = DEFAULT_START_DATE,
  endDate: string = DEFAULT_END_DATE,
  limit?: number
): Promise<SyntheticPortfolioSnapshot[]> => {
  try {
    const params: {
      action: string;
      synthetic_portfolio_id: string;
      start_date: string;
      end_date: string;
      limit?: number;
    } = {
      action: 'get_portfolio_snapshots', // Different action for specific synthetic portfolio
      synthetic_portfolio_id: syntheticPortfolioId,
      start_date: startDate,
      end_date: endDate,
    };

    if (limit) {
      params.limit = limit;
    }

    const response = await api.get(API_ENDPOINTS.SYNTHETIC, { params });

    if (response.data.success) {
      return response.data.data.snapshots || [];
    } else {
      throw new Error(
        response.data.message || 'Failed to fetch specific synthetic portfolio snapshots'
      );
    }
  } catch (error) {
    console.error('Error fetching specific synthetic portfolio snapshots:', error);
    throw error;
  }
};

/**
 * Get synthetic portfolio health check
 */
export const getSyntheticPortfolioHealth = async (): Promise<{
  status: string;
  message: string;
}> => {
  try {
    const response = await api.get(API_ENDPOINTS.SYNTHETIC, {
      params: {
        action: API_ACTIONS.HEALTH_CHECK,
      },
    });

    return response.data;
  } catch (error) {
    console.error('Error checking synthetic portfolio service health:', error);
    throw error;
  }
};
