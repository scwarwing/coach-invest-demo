@echo off
REM Start frontend locally with AWS API configuration

echo 🚀 Starting LLM Investing Coach Frontend
echo 🔗 Connecting to AWS Lambda APIs
echo ==================================================

REM Set API key from .env.production if not already set
if "%REACT_APP_API_KEY%"=="" (
    set REACT_APP_API_KEY=your_APP_API_KEY
    echo 🔑 Using API key from .env.production
) else (
    echo 🔑 Using API key from environment variable
)

REM Set environment variables for local development with AWS APIs
set REACT_APP_API_URL=https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev
set REACT_APP_ENVIRONMENT=development

echo 📡 API URL: %REACT_APP_API_URL%
echo 🔑 API Key: %REACT_APP_API_KEY:~0,8%...
echo.

REM Install dependencies if needed
if not exist "node_modules" (
    echo 📦 Installing dependencies...
    npm install
)

echo 🌐 Starting development server...
echo    Frontend will be available at: http://localhost:3000
echo    Press Ctrl+C to stop
echo.

REM Start the development server
npm start