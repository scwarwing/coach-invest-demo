# LLM Investing Coach

A comprehensive portfolio analytics application powered by LLM, providing AI-driven investment insights, behavioral attribution analysis, and real-time market data integration.

## 🏗️ Current Architecture

This application is built on a modern serverless architecture using AWS services:

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   React Frontend│    │   API Gateway   │    │ Lambda Functions│
│   (TypeScript)  │◄──►│   (REST API)    │◄──►│   (Python)      │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                                               │
         ▼                                               ▼
┌─────────────────┐                            ┌─────────────────┐
│   S3 Hosting    │                            │   DynamoDB      │
│  (Static Site)  │                            │  (NoSQL Data)   │
└─────────────────┘                            └─────────────────┘
```

## 🎯 Key Features

### Portfolio Analytics
- **Behavioral Attribution Analysis** - Advanced performance attribution using Modified Dietz methodology
- **Position Tracking** - Real-time position snapshots and historical analysis
- **Synthetic Portfolios** - Equal-weighted and market-cap-weighted portfolio generation
- **Performance Metrics** - Comprehensive risk and return analytics

### AI-Powered Insights
- **Coach Portfolio Commentary** - AI-generated daily portfolio briefing using AWS Bedrock
- **Coach Insight** - AI-generated investment insights using AWS Bedrock
- **Coach Consult** - AI-generated transaction execution consultation using AWS Bedrock

### Market Data
- **Market Data Integration** - Live stock prices and historical data
- **DynamoDB Storage** - Scalable NoSQL database for portfolio data

## 🚀 Quick Start

### Prerequisites
- AWS CLI configured with appropriate permissions
- Node.js 18+ for frontend development
- Python 3.11+ for Lambda functions

### Quick Setup
```bash
# 1. Setup development environment
uv run scripts/dev.py setup

# 2. Configure your AWS values (one-time setup)
cp .env.example .env
# Edit .env with your actual AWS API Gateway URL and key

# 3. Apply configuration to all project files
uv run scripts/dev.py configure

# 4. Start frontend development
uv run scripts/dev.py frontend
# Opens http://localhost:3000
```

### Configuration Management
The application uses a centralized `.env` file for all configuration:

```bash
# Check current configuration
uv run scripts/dev.py config

# Validate configuration
uv run scripts/load_env.py validate

# Re-apply configuration to all files
uv run scripts/dev.py configure
```

### API Endpoints
The application uses AWS API Gateway with the following endpoints:

- **Market Data**: `GET /market` - Real-time stock prices and historical data
- **Portfolios**: `GET /portfolios` - Portfolio snapshots and analytics
- **Positions**: `GET /positions` - Position tracking and transactions
- **Synthetic Portfolios**: `GET /synthetic` - Generated portfolio analysis
- **AI Commentary**: `GET /llm` - AI-powered investment insights

### Example API Usage
```bash
# Test API endpoints using development script
uv run scripts/dev.py test

# Or manually (replace with your actual API Gateway URL)
curl "https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev/market"

# Get portfolio data
curl "https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev/portfolios?portfolio_id=demo_1_portfolio_1"

# Get market data
curl "https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev/market?action=get_current_prices&tickers=AAPL,GOOGL,MSFT"
```

## 📁 Project Structure

```
llm_investing_coach/
├── .env.example                 # Environment configuration template
├── frontend/                    # React TypeScript application
│   ├── .env.example            # Frontend environment template
│   ├── .env.development        # Development environment (not committed)
│   ├── .env.production         # Production environment (not committed)
│   ├── src/
│   │   ├── components/          # React components
│   │   ├── services/            # API client services
│   │   ├── pages/               # Application pages
│   │   └── types/               # TypeScript definitions
│   └── public/                  # Static assets
├── backend/                     # AWS Lambda functions
│   ├── infrastructure/aws/      # CloudFormation templates
│   │   ├── lambda_functions/    # Lambda function handlers
│   │   ├── cloudformation/      # Infrastructure as code
│   │   └── deployment/          # Deployment scripts
│   └── shared/                  # Shared Lambda code
│       ├── domain/              # Business logic
│       ├── services/            # Service layer
│       └── utils/               # Utility functions
├── data/                        # Demo data and samples
├── docs/                        # Documentation
├── tests/                       # Test suites
├── tools/                       # Utility scripts
└── scripts/                     # Development automation
    ├── dev.py                  # Main development script
    └── load_env.py             # Environment configuration loader
```

## 🛠️ Technology Stack

### Frontend
- **React 18** with TypeScript
- **Styled Components** for styling
- **Recharts** for data visualization
- **Axios** for API communication
- **React Router** for navigation

### Backend (AWS Serverless)
- **AWS Lambda** - Serverless compute
- **API Gateway** - REST API management
- **DynamoDB** - NoSQL database
- **AWS Bedrock** - AI/ML services
- **Python 3.11** - Runtime environment

### Data & Analytics
- **yfinance** - Real market data
- **Pandas/NumPy** - Data processing
- **Modified Dietz** - Performance attribution
- **Behavioral Attribution** - Advanced analytics

## 📊 Core Analytics

### Behavioral Attribution
The application implements sophisticated behavioral attribution analysis:
- **Security Selection** - Impact of individual stock picks
- **Asset Allocation** - Portfolio weighting effects
- **Market Timing** - Entry/exit timing analysis
- **Interaction Effects** - Combined impact analysis

### Performance Metrics
- **Modified Dietz Returns** - Time-weighted return calculations
- **Risk Analytics** - Volatility, Sharpe ratio, drawdown analysis
- **Position Tracking** - Individual holding performance
- **Portfolio Snapshots** - Historical performance tracking

## 🔧 Development

### Local Development
```bash
# Frontend development
cd frontend
npm install
npm start

# Test API endpoints
npm run test:api
```

### Deployment
```bash
# Deploy frontend to S3
cd frontend
npm run deploy:aws

# Deploy Lambda functions
cd backend/infrastructure/aws/deployment
python deploy_all_functions.py
```

## 📈 Performance Features

### Optimized Data Processing
- **Parallel Data Fetching** - Concurrent API calls
- **Efficient DynamoDB Queries** - Optimized query patterns
- **Memory Management** - Efficient data processing
- **Connection Pooling** - Reusable database connections

## 🔒 Security & Compliance

- **API Gateway Authentication** - AWS-managed API keys
- **CORS Configuration** - Secure cross-origin requests
- **Data Validation** - Input sanitization and validation
- **Error Handling** - Comprehensive error management
- **No Sensitive Data** - No hardcoded credentials or keys

## 📚 Documentation

Comprehensive documentation is available in the `docs/` directory:

- **[Environment Configuration](docs/ENVIRONMENT_CONFIGURATION.md)** - Configuration management guide
- **[API Gateway Implementation](docs/AWS_API_KEY_SETUP.md)** - Complete API documentation
- **[Frontend Deployment](docs/FRONTEND_DEPLOYMENT.md)** - Deployment guide

## 🧪 Testing

```bash
# Run frontend tests
cd frontend
npm test

# Test backend
uv run scripts/dev.py test

```

## 🚀 Deployment Status

### ✅ Production Ready Components
- **Frontend**: Deployed to S3 with CloudFront
- **API Gateway**: All endpoints functional with CORS
- **Lambda Functions**: 5 functions deployed and tested
- **DynamoDB**: Tables configured with proper indexes
- **Market Data**: Real-time integration with yfinance

### 📊 API Completion Status
- **Market Data API**: 100% complete (5/5 actions)
- **Portfolio API**: 100% complete (4/4 actions)  
- **Position API**: 100% complete (5/5 actions)
- **Synthetic Portfolio API**: 100% complete (5/5 actions)
- **AI Commentary API**: 100% complete (2/2 actions)

## 💰 Cost Optimization

The serverless architecture provides cost-effective scaling:
- **Lambda**: Pay per request, no idle costs
- **DynamoDB**: On-demand pricing for variable workloads
- **API Gateway**: $3.50 per million API calls
- **S3 + CloudFront**: ~$5-20/month for typical usage


## 📄 License

# All Rights Reserved © 2025 CoachInvest

This work is provided for educational purposes only.
No part of this code may be used, copied, or distributed
outside of a private fork of this repository without
explicit written permission from the copyright holder.

Commercial use is strictly prohibited.

---

**Built with AWS serverless architecture. Optimized for performance. Ready for scale.** 🚀