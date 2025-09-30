import { API_ENDPOINTS, API_ACTIONS } from '../constants';

import api from './api';

// Cache for commentary responses
interface CacheEntry {
  data: CommentaryResponse;
  timestamp: number;
}

const commentaryCache = new Map<string, CacheEntry>();
const CACHE_DURATION = 5 * 60 * 1000; // 5 minutes in milliseconds

export interface InsightData {
  category: 'buy' | 'sell' | 'sizing' | 'market';
  title: string;
  description: string;
  confidence: 'high' | 'medium' | 'low';
}

export interface CommentaryResponse {
  success?: boolean;
  status?: string;
  data?: {
    portfolio_id: string;
    commentary_type: string;
    commentary: {
      insight: InsightData[];
      comment: string;
    };
    generated_at: string;
  };
  error?: string;
  message?: string;
}

export interface CommentaryRequest {
  portfolioId: string;
  commentaryType?: 'brief' | 'detailed';
}

/**
 * Sleep utility for retry delays
 */
const sleep = (ms: number): Promise<void> => new Promise(resolve => setTimeout(resolve, ms));

/**
 * Fetch AI-generated portfolio commentary with retry logic and caching
 */
export const getPortfolioCommentary = async ({
  portfolioId,
  commentaryType = 'detailed',
}: CommentaryRequest): Promise<CommentaryResponse> => {
  // Create cache key
  const cacheKey = `${portfolioId}-${commentaryType}`;

  // Check cache first
  const cachedEntry = commentaryCache.get(cacheKey);
  if (cachedEntry && Date.now() - cachedEntry.timestamp < CACHE_DURATION) {
    return cachedEntry.data;
  }

  // Retry logic: attempt up to 3 times (initial + 2 retries)
  const maxRetries = 2;
  let lastError: unknown;

  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    try {
      // Use a longer timeout for AI commentary generation (2 minutes)
      const response = await api.get(API_ENDPOINTS.LLM, {
        params: {
          action: API_ACTIONS.PORTFOLIO_COMMENT,
          portfolio_id: portfolioId,
          commentary_type: commentaryType,
        },
        timeout: 120000, // 2 minutes timeout for AI generation
      });

      const result = response.data;

      // Cache successful response
      if (result.success || result.status === 'success') {
        commentaryCache.set(cacheKey, {
          data: result,
          timestamp: Date.now(),
        });
      }

      return result;
    } catch (error: unknown) {
      lastError = error;
      console.error(`Error fetching portfolio commentary (attempt ${attempt + 1}):`, error);

      // If this is not the last attempt, wait before retrying
      if (attempt < maxRetries) {
        const delay = Math.pow(2, attempt) * 1000; // Exponential backoff: 1s, 2s, 4s
        await sleep(delay);
      }
    }
  }

  // All retries failed, return error response
  const errorMessage =
    (lastError as { code?: string })?.code === 'ECONNABORTED'
      ? 'AI commentary generation is taking longer than expected. Please try again.'
      : (lastError as { response?: { data?: { error?: string } }; message?: string }).response?.data
          ?.error ||
        (lastError as Error).message ||
        'Failed to fetch commentary after multiple attempts';

  return {
    success: false,
    error: errorMessage,
  };
};

/**
 * Parse commentary text - now handles pre-formatted HTML from backend
 */
export const parseCommentaryText = (text: string): string => {
  if (!text) return '';

  // Check if the text is already HTML (contains HTML tags)
  const isHTML = /<[^>]*>/g.test(text);

  if (isHTML) {
    // Text is already HTML formatted from backend, return as-is
    return text;
  }

  // Fallback: Convert plain text bullet points to HTML list (for backward compatibility)
  const lines = text
    .split('\n')
    .map(line => line.trim())
    .filter(line => line);
  let html = '';
  let inList = false;

  for (const line of lines) {
    // Check for bullet points (•, -, *, or numbered lists)
    const isBulletPoint = /^[•\-*]\s+/.test(line) || /^\d+\.\s+/.test(line);

    if (isBulletPoint) {
      if (!inList) {
        html += '<ul>';
        inList = true;
      }
      // Remove bullet point markers and clean up the text
      const listItem = line.replace(/^[•\-*]\s+/, '').replace(/^\d+\.\s+/, '');
      html += `<li>${listItem}</li>`;
    } else {
      if (inList) {
        html += '</ul>';
        inList = false;
      }
      if (line) {
        html += `<p>${line}</p>`;
      }
    }
  }

  if (inList) {
    html += '</ul>';
  }

  return html;
};

/**
 * Format currency values
 */
export const formatCurrency = (value: number): string => {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(value);
};

/**
 * Format percentage values
 */
export const formatPercentage = (value: number): string => {
  return `${(value * 100).toFixed(2)}%`;
};
