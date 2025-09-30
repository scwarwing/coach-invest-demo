/**
 * Market Data API service functions
 */

import { API_ENDPOINTS, API_ACTIONS, DEFAULT_START_DATE, DEFAULT_END_DATE } from '../constants';

import api from './api';

// Cache for market data
interface CacheEntry<T> {
  data: T;
  timestamp: number;
  expiry: number;
}

class MarketDataCache {
  private cache = new Map<string, CacheEntry<unknown>>();
  private readonly DEFAULT_TTL = 5 * 60 * 1000; // 5 minutes for current prices
  private readonly HISTORICAL_TTL = 30 * 60 * 1000; // 30 minutes for historical data

  set<T>(key: string, data: T, ttl?: number): void {
    const now = Date.now();
    this.cache.set(key, {
      data,
      timestamp: now,
      expiry: now + (ttl || this.DEFAULT_TTL),
    });
  }

  get<T>(key: string): T | null {
    const entry = this.cache.get(key);
    if (!entry) return null;

    if (Date.now() > entry.expiry) {
      this.cache.delete(key);
      return null;
    }

    return entry.data as T;
  }

  clear(): void {
    this.cache.clear();
  }

  getHistoricalTTL(): number {
    return this.HISTORICAL_TTL;
  }
}

const marketDataCache = new MarketDataCache();

export interface StockPrice {
  ticker: string;
  price: number;
  timestamp: string;
}

export interface MarketData {
  [ticker: string]: number;
}

/**
 * Get current stock prices for multiple tickers
 */
export const getCurrentPrices = async (tickers: string[]): Promise<MarketData> => {
  const cacheKey = `current_prices_${tickers.sort().join(',')}`;

  // Check cache first
  const cached = marketDataCache.get<MarketData>(cacheKey);
  if (cached) {
    return cached;
  }

  try {
    const response = await api.get(API_ENDPOINTS.MARKET_DATA, {
      params: {
        action: API_ACTIONS.GET_CURRENT_PRICES,
        tickers: tickers.join(','),
      },
    });

    if (response.data.success || response.data.prices) {
      const data = response.data.prices || response.data.data?.prices || {};
      // Cache the result
      marketDataCache.set(cacheKey, data);
      return data;
    } else {
      throw new Error(response.data.message || 'Failed to fetch current prices');
    }
  } catch (error) {
    console.error('Error fetching current prices:', error);
    throw error;
  }
};

/**
 * Get market data for portfolio tickers
 */
export const getPortfolioMarketData = async (
  tickers: string[],
  date?: string
): Promise<MarketData> => {
  try {
    const params: { action: string; tickers: string; date?: string } = {
      action: 'get_portfolio_market_data',
      tickers: tickers.join(','),
    };

    if (date) {
      params.date = date;
    }

    const response = await api.get(API_ENDPOINTS.MARKET_DATA, { params });

    if (response.data.success || response.data.market_data) {
      return response.data.market_data || response.data.data?.market_data || {};
    } else {
      throw new Error(response.data.message || 'Failed to fetch portfolio market data');
    }
  } catch (error) {
    console.error('Error fetching portfolio market data:', error);
    throw error;
  }
};

/**
 * Get general market data
 */
export const getMarketData = async (tickers?: string[]): Promise<MarketData> => {
  if (!tickers || tickers.length === 0) {
    return {};
  }

  try {
    // Call each ticker in parallel with correct parameters
    const promises = tickers.map(async ticker => {
      const params = {
        action: API_ACTIONS.GET_HISTORICAL_DATA,
        ticker, // Single ticker, not tickers
        start_date: DEFAULT_START_DATE,
        end_date: DEFAULT_END_DATE,
      };

      const response = await api.get(API_ENDPOINTS.MARKET_DATA, { params });

      if (response.data.success || response.data.data) {
        // Return the ticker and its data
        return { ticker, data: response.data.data || response.data };
      } else {
        console.warn(`Failed to fetch historical data for ${ticker}:`, response.data.message);
        return { ticker, data: null };
      }
    });

    // Wait for all parallel requests to complete
    const results = await Promise.all(promises);

    // Convert results to MarketData format
    const marketData: MarketData = {};
    results.forEach(({ ticker, data }) => {
      if (data) {
        // Extract the latest price or relevant data point
        marketData[ticker] = data.current_price || data.close || 0;
      }
    });
    return marketData;
  } catch (error) {
    console.error('❌ Error fetching historical market data:', error);
    throw error;
  }
};

/**
 * Get historical market data for a ticker
 */
export const getHistoricalMarketData = async (
  ticker: string,
  startDate?: string,
  endDate?: string
): Promise<{ date: string; price: number }[]> => {
  const cacheKey = `historical_${ticker}_${startDate || 'no_start'}_${endDate || 'no_end'}`;

  // Check cache first
  const cached = marketDataCache.get<{ date: string; price: number }[]>(cacheKey);
  if (cached) {
    return cached;
  }

  try {
    const params: { action: string; ticker: string; start_date?: string; end_date?: string } = {
      action: API_ACTIONS.GET_HISTORICAL_DATA,
      ticker,
    };

    if (startDate) {
      params.start_date = startDate;
    }

    if (endDate) {
      params.end_date = endDate;
    }

    const response = await api.get(API_ENDPOINTS.MARKET_DATA, { params });

    if (response.data.success && response.data.data?.data) {
      // Convert the backend format to frontend format
      const historicalData = response.data.data.data;
      const result: { date: string; price: number }[] = [];

      for (const [date, priceData] of Object.entries(historicalData)) {
        const data = priceData as { close?: number; adj_close?: number };
        result.push({
          date,
          price: data.close || data.adj_close || 0,
        });
      }

      // Sort by date
      result.sort((a, b) => new Date(a.date).getTime() - new Date(b.date).getTime());

      // Cache the result with longer TTL for historical data
      marketDataCache.set(cacheKey, result, marketDataCache.getHistoricalTTL());
      return result;
    } else {
      throw new Error(response.data.message || 'Failed to fetch historical market data');
    }
  } catch (error) {
    console.error('Error fetching historical market data:', error);
    throw error;
  }
};

/**
 * Get market data health check
 */
export const getMarketDataHealth = async (): Promise<{ status: string; message: string }> => {
  try {
    const response = await api.get(API_ENDPOINTS.MARKET_DATA, {
      params: {
        action: API_ACTIONS.HEALTH_CHECK,
      },
    });

    return response.data;
  } catch (error) {
    console.error('Error checking market data service health:', error);
    throw error;
  }
};

/**
 * Clear market data cache
 */
export const clearMarketDataCache = (): void => {
  marketDataCache.clear();
};

/**
 * Get cache statistics
 */
export const getCacheStats = (): { size: number } => {
  return {
    size: marketDataCache['cache'].size,
  };
};
