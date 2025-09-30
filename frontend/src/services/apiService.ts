import api from './api';

// Types for stock data
export interface StockInfo {
  symbol: string;
  name: string;
  current_price: number;
  market_cap: number;
  pe_ratio: number;
  dividend_yield: number;
  daily_change?: number;
  daily_change_percent?: number;
  last_updated?: string;
}

export interface StockHistoryPoint {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface PeriodChange {
  period: string;
  change: number;
  change_percent: number;
  start_price: number;
  end_price: number;
  data_points: number;
}

export interface Portfolio {
  id: string;
  name: string;
  description: string;
  risk_level: string;
  total_value: number;
  holdings: Holding[];
  created_at: string;
  updated_at: string;
}

export interface Holding {
  symbol: string;
  shares: number;
  average_cost: number;
  current_price: number;
  market_value: number;
  gain_loss: number;
  gain_loss_percent: number;
}

export interface PortfolioPerformance {
  portfolio_id: string;
  total_value: number;
  total_gain_loss: number;
  total_gain_loss_percent: number;
  day_change: number;
  day_change_percent: number;
  holdings_performance: Holding[];
}

// Custom portfolio metrics (0.0 to 100.0, where 50.0 = benchmark performance)
export interface CustomMetrics {
  buying: number; // 0.0-100.0 score
  sizing: number; // 0.0-100.0 score
  selling: number; // 0.0-100.0 score
  benchmark_name: string;
}

// AI Coach insights
export interface AIInsight {
  id: string;
  type: 'buy' | 'sell' | 'size' | 'general';
  title: string;
  description: string;
  confidence: number;
  keywords: string[];
  generated_at: string;
}

// Portfolio performance comparison data
export interface PortfolioComparisonData {
  date: string;
  portfolio_value: number;
  benchmark_value: number;
  portfolio_return: number;
  benchmark_return: number;
}

// Constituent performance for portfolio holdings
export interface ConstituentPerformance {
  symbol: string;
  name: string;
  currentPrice: number;
  change: number;
  changePercent: number;
  weight: number;
  value: number;
  return_1d: number;
  return_1w: number;
  return_1m: number;
  return_3m: number;
  return_1y: number;
  market_value: number;
}

export interface Conversation {
  id: string;
  user_id: string;
  question: string;
  response: string;
  timestamp: string;
  context: object;
}

// Market Data API calls
export const marketApi = {
  // Get all available stocks
  getStocks: async (): Promise<StockInfo[]> => {
    const response = await api.get('/market/stocks');
    return response.data;
  },

  // Get specific stock information
  getStock: async (symbol: string): Promise<StockInfo> => {
    const response = await api.get(`/market/stocks/${symbol}`);
    return response.data;
  },

  // Get stock price history
  getStockHistory: async (symbol: string, days: number = 30): Promise<StockHistoryPoint[]> => {
    const response = await api.get(`/market/stocks/${symbol}/history`, {
      params: { days },
    });
    return response.data;
  },

  // Get period-specific price change
  getPeriodChange: async (symbol: string, period: string): Promise<PeriodChange> => {
    const response = await api.get(`/market/stocks/${symbol}/change/${period}`);
    return response.data;
  },
};

// Portfolio API calls
export const portfolioApi = {
  // Get all portfolios
  getPortfolios: async (): Promise<Portfolio[]> => {
    const response = await api.get('/portfolios');
    return response.data;
  },

  // Get specific portfolio
  getPortfolio: async (id: string): Promise<Portfolio> => {
    const response = await api.get(`/portfolios/${id}`);
    return response.data;
  },

  // Get portfolio performance
  getPortfolioPerformance: async (id: string): Promise<PortfolioPerformance> => {
    const response = await api.get(`/portfolios/${id}/performance`);
    return response.data;
  },

  // Create new portfolio
  createPortfolio: async (
    portfolio: Omit<Portfolio, 'id' | 'created_at' | 'updated_at'>
  ): Promise<Portfolio> => {
    const response = await api.post('/portfolios', portfolio);
    return response.data;
  },

  // Update portfolio
  updatePortfolio: async (id: string, portfolio: Partial<Portfolio>): Promise<Portfolio> => {
    const response = await api.put(`/portfolios/${id}`, portfolio);
    return response.data;
  },

  // Delete portfolio
  deletePortfolio: async (id: string): Promise<void> => {
    await api.delete(`/portfolios/${id}`);
  },

  // Get custom portfolio metrics
  getCustomMetrics: async (id: string): Promise<CustomMetrics> => {
    const response = await api.get(`/portfolios/${id}/metrics`);
    return response.data;
  },

  // Get portfolio vs benchmark comparison data
  getComparisonData: async (
    id: string,
    period: string = '1Y'
  ): Promise<PortfolioComparisonData[]> => {
    const response = await api.get(`/portfolios/${id}/comparison`, {
      params: { period },
    });
    return response.data;
  },

  // Get constituent performance data
  getConstituentsPerformance: async (id: string): Promise<ConstituentPerformance[]> => {
    const response = await api.get(`/portfolios/${id}/constituents`);
    return response.data;
  },
};

// AI Coach API calls
export const aiApi = {
  // Chat with AI coach
  chat: async (message: string, userId: string): Promise<{ response: string }> => {
    const response = await api.post('/ai/chat', {
      message,
      user_id: userId,
    });
    return response.data;
  },

  // Analyze portfolio with AI
  analyzePortfolio: async (portfolioId: string, userId: string): Promise<{ analysis: string }> => {
    const response = await api.post('/ai/analyze-portfolio', {
      portfolio_id: portfolioId,
      user_id: userId,
    });
    return response.data;
  },

  // Get conversation history
  getConversations: async (userId: string): Promise<Conversation[]> => {
    const response = await api.get(`/ai/conversations/${userId}`);
    return response.data;
  },
};

// Health check
export const healthApi = {
  check: async (): Promise<{ status: string; timestamp: string }> => {
    const response = await api.get('/health');
    return response.data;
  },
};
