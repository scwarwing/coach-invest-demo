import axios from 'axios';

// Create axios instance with base configuration
const api = axios.create({
  baseURL:
    process.env.REACT_APP_API_URL ||
    'https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev',
  timeout: 59000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor for adding API key
api.interceptors.request.use(
  config => {
    // Add API key if available (AWS API Gateway API Key)
    const apiKey = process.env.REACT_APP_API_KEY || localStorage.getItem('api_key');
    if (apiKey) {
      config.headers['X-API-Key'] = apiKey;
    }
    return config;
  },
  error => {
    return Promise.reject(error);
  }
);

// Response interceptor for handling errors globally
api.interceptors.response.use(
  response => response,
  error => {
    if (error.response?.status === 401 || error.response?.status === 403) {
      // Handle unauthorized access (invalid or missing API key)
      console.error('API Key authentication failed. Please check your API key.');
      // In production, you might want to redirect to an error page or show a message
    }
    return Promise.reject(error);
  }
);

export default api;
