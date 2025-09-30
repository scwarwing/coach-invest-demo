#!/bin/bash
# Start frontend locally with AWS API configuration

echo "🚀 Starting LLM Investing Coach Frontend"
echo "🔗 Connecting to AWS Lambda APIs"
echo "=" * 50

# Check if API key is set
if [ -z "$REACT_APP_API_KEY" ]; then
    echo "⚠️  Warning: REACT_APP_API_KEY not set"
    echo "   The frontend will connect to AWS APIs but may fail authentication"
    echo "   Set your API key: export REACT_APP_API_KEY=your-aws-api-gateway-key"
    echo ""
fi

# Set environment variables for local development with AWS APIs
export REACT_APP_API_URL="${REACT_APP_API_URL:-https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev}"
export REACT_APP_ENVIRONMENT="development"

echo "📡 API URL: $REACT_APP_API_URL"
echo "🔑 API Key: ${REACT_APP_API_KEY:0:8}..." # Show only first 8 chars
echo ""

# Install dependencies if needed
if [ ! -d "node_modules" ]; then
    echo "📦 Installing dependencies..."
    npm install
fi

echo "🌐 Starting development server..."
echo "   Frontend will be available at: http://localhost:3000"
echo "   Press Ctrl+C to stop"
echo ""

# Start the development server
npm start