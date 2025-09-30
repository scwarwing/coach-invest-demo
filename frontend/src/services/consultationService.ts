import { API_ENDPOINTS } from '../constants';

import api from './api';

export interface TransactionConsultRequest {
  portfolio_id: string;
  transaction_type: 'buy' | 'sell';
  ticker: string;
  shares: number;
}

export interface ConsultationResponse {
  confidence: 'high' | 'medium' | 'low';
  description: string;
  category: string;
}

export interface TransactionConsultResponse {
  status: 'success' | 'error';
  data?: {
    portfolio_id: string;
    consult: ConsultationResponse;
    generated_at: string;
  };
  error?: string;
}

// API response format (what the server actually returns)
interface ApiResponse {
  success: boolean;
  data: {
    portfolio_id: string;
    consult: ConsultationResponse;
    generated_at: string;
  };
  message: string;
}

export const consultTransaction = async (
  request: TransactionConsultRequest
): Promise<TransactionConsultResponse> => {
  try {
    const response = await api.post(
      API_ENDPOINTS.LLM,
      {
        action: 'transaction_consult',
        ...request,
      },
      {
        timeout: 120000, // 2 minutes timeout for LLM consultation
      }
    );

    const apiResponse: ApiResponse = response.data;

    // Convert API response format to our expected format
    if (apiResponse.success && apiResponse.data) {
      return {
        status: 'success' as const,
        data: apiResponse.data,
      };
    } else {
      return {
        status: 'error' as const,
        error: 'Invalid response format from server',
      };
    }
  } catch (error: unknown) {
    // Determine user-friendly error message
    let userMessage = 'Failed to consult coach';

    if (error && typeof error === 'object' && 'response' in error) {
      const axiosError = error as {
        response?: { status?: number; data?: { error?: string } };
        code?: string;
      };
      if (axiosError.response?.status === 404) {
        userMessage = 'Consultation service not found. Please check if the API is available.';
      } else if (axiosError.response?.status === 500) {
        userMessage = 'Server error occurred. Please try again later.';
      } else if (axiosError.response?.status === 403 || axiosError.response?.status === 401) {
        userMessage = 'Authentication failed. Please check your API key.';
      } else if (axiosError.code === 'ECONNABORTED') {
        userMessage = 'Request timed out. The consultation is taking longer than expected.';
      } else if (axiosError.code === 'NETWORK_ERROR' || !axiosError.response) {
        userMessage = 'Network error. Please check your internet connection.';
      } else if (axiosError.response?.data?.error) {
        userMessage = axiosError.response.data.error;
      }
    }

    return {
      status: 'error',
      error: userMessage,
    };
  }
};
