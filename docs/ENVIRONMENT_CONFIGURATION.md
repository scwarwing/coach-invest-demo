# Environment Configuration Guide

## Overview

The LLM Investing Coach uses a centralized environment configuration system that automatically loads settings from `.env` files. This system provides secure, flexible configuration management for both development and production environments.

## Configuration Architecture

### Configuration Files

```
llm_investing_coach/
├── .env.example                 # Root environment template
├── .env                        # Root environment (not committed)
├── frontend/
│   ├── .env.example            # Frontend template
│   ├── .env.development        # Development config (not committed)
│   └── .env.production         # Production config (not committed)
└── scripts/
    └── load_env.py             # Configuration loader
```

### Configuration Loader (`scripts/load_env.py`)

The configuration system provides:
- **Automatic environment loading** from `.env` files
- **Variable substitution** using `${VAR}` syntax
- **Default value management** for required settings
- **Configuration validation** with security checks
- **Environment-specific overrides**

## Setup Instructions

### 1. Root Environment Configuration

```bash
# Copy the template
cp .env.example .env

# Edit with your AWS settings
nano .env
```

**Required Variables:**
```bash
# AWS API Gateway Configuration
AWS_API_GATEWAY_URL=https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev
AWS_API_GATEWAY_KEY=your-api-gateway-key-here
AWS_REGION=us-east-1

# Frontend Deployment
AWS_S3_BUCKET=your-frontend-bucket-name

# Development Settings
REACT_APP_ENVIRONMENT=development
DEBUG=false
LOG_LEVEL=info
```

### 2. Frontend Environment Configuration

```bash
# Copy templates
cp frontend/.env.example frontend/.env.development
cp frontend/.env.example frontend/.env.production

# Edit development config
nano frontend/.env.development
```

**Frontend Variables:**
```bash
# Development Environment
REACT_APP_API_URL=https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev
REACT_APP_ENVIRONMENT=development
REACT_APP_API_KEY=your-api-gateway-key-here
REACT_APP_DEBUG=false
```

### 3. Validation

```bash
# Validate configuration
uv run scripts/load_env.py validate

# View current configuration (sensitive values masked)
uv run scripts/load_env.py
```

## Configuration Features

### Variable Substitution

The system supports variable substitution using `${VAR}` syntax:

```bash
# In .env file
AWS_REGION=us-east-1
AWS_API_GATEWAY_URL=https://abc123.execute-api.${AWS_REGION}.amazonaws.com/dev
```

### Default Values

The configuration loader provides sensible defaults:

```python
defaults = {
    'AWS_API_GATEWAY_URL': 'https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev',
    'AWS_API_GATEWAY_KEY': 'your-api-gateway-key-here',
    'AWS_REGION': 'us-east-1',
    'AWS_S3_BUCKET': 'your-frontend-bucket-name',
    'REACT_APP_ENVIRONMENT': 'development',
    'DEBUG': 'false',
    'LOG_LEVEL': 'info'
}
```

### Security Features

- **Sensitive value masking** in logs and output
- **Placeholder detection** to prevent accidental use of example values
- **Required variable validation**
- **No hardcoded credentials** in source code

## Integration with Development Scripts

### Automatic Loading

The `scripts/dev.py` development script automatically loads configuration:

```python
# Load environment configuration
try:
    from scripts.load_env import get_config
    CONFIG = get_config()
except ImportError:
    print("⚠️  Could not load environment configuration")
    CONFIG = {}

# Use configuration
API_GATEWAY_URL = CONFIG.get('AWS_API_GATEWAY_URL', 'fallback-url')
```

### Development Commands

```bash
# Start frontend with environment-based configuration
uv run scripts/dev.py frontend

# Test API endpoints using configured URLs
uv run scripts/dev.py test

# Validate environment configuration
uv run scripts/load_env.py validate
```

## Environment-Specific Configuration

### Development Environment

```bash
# .env (root)
AWS_API_GATEWAY_URL=https://dev-api.execute-api.us-east-1.amazonaws.com/dev
REACT_APP_ENVIRONMENT=development
DEBUG=true
LOG_LEVEL=debug
```

```bash
# frontend/.env.development
REACT_APP_API_URL=https://dev-api.execute-api.us-east-1.amazonaws.com/dev
REACT_APP_ENVIRONMENT=development
REACT_APP_DEBUG=true
```

### Production Environment

```bash
# .env (root)
AWS_API_GATEWAY_URL=https://prod-api.execute-api.us-east-1.amazonaws.com/prod
REACT_APP_ENVIRONMENT=production
DEBUG=false
LOG_LEVEL=info
```

```bash
# frontend/.env.production
REACT_APP_API_URL=https://prod-api.execute-api.us-east-1.amazonaws.com/prod
REACT_APP_ENVIRONMENT=production
REACT_APP_DEBUG=false
GENERATE_SOURCEMAP=false
```

## Troubleshooting

### Common Issues

1. **Configuration not loading:**
   ```bash
   # Check if .env file exists
   ls -la .env
   
   # Validate configuration
   uv run scripts/load_env.py validate
   ```

2. **Placeholder values detected:**
   ```bash
   # Error: Placeholder values detected: AWS_API_GATEWAY_URL
   # Solution: Update .env with your actual AWS API Gateway URL
   ```

3. **Missing required variables:**
   ```bash
   # Error: Missing required environment variables: AWS_API_GATEWAY_KEY
   # Solution: Add the missing variable to your .env file
   ```

### Debug Commands

```bash
# View configuration (sensitive values masked)
uv run scripts/load_env.py

# Validate all settings
uv run scripts/load_env.py validate

# Check environment variables in shell
echo $AWS_API_GATEWAY_URL
echo $REACT_APP_API_URL
```

## Security Best Practices

### File Management
- ✅ **Never commit** `.env`, `.env.development`, or `.env.production` files
- ✅ **Use `.env.example`** files as templates
- ✅ **Add `.env*`** to `.gitignore` (except `.env.example`)

### Variable Management
- ✅ **Use environment variables** for all sensitive configuration
- ✅ **Rotate API keys** regularly (monthly/quarterly)
- ✅ **Use different keys** for development and production
- ✅ **Validate configuration** before deployment

### Access Control
- ✅ **Limit access** to production environment files
- ✅ **Use AWS Secrets Manager** for production secrets
- ✅ **Monitor configuration changes** in production
- ✅ **Audit environment access** regularly

## Migration from Hardcoded Configuration

If you're migrating from hardcoded configuration:

1. **Create environment files:**
   ```bash
   cp .env.example .env
   cp frontend/.env.example frontend/.env.development
   ```

2. **Move hardcoded values to environment:**
   ```bash
   # Old: API_GATEWAY_URL = "https://abc123.execute-api.us-east-1.amazonaws.com/dev"
   # New: API_GATEWAY_URL = CONFIG.get('AWS_API_GATEWAY_URL', 'fallback')
   ```

3. **Update configuration files:**
   ```bash
   # Add your actual values to .env files
   AWS_API_GATEWAY_URL=https://your-actual-api-gateway-url
   ```

4. **Validate migration:**
   ```bash
   uv run scripts/load_env.py validate
   uv run scripts/dev.py test
   ```

## Configuration Reference

### Root Environment Variables

| Variable | Description | Required | Default |
|----------|-------------|----------|---------|
| `AWS_API_GATEWAY_URL` | API Gateway endpoint URL | Yes | Example URL |
| `AWS_API_GATEWAY_KEY` | API Gateway API key | Yes | Example key |
| `AWS_REGION` | AWS region | Yes | `us-east-1` |
| `AWS_S3_BUCKET` | Frontend hosting bucket | No | Example bucket |
| `DEBUG` | Enable debug logging | No | `false` |
| `LOG_LEVEL` | Logging level | No | `info` |

### Frontend Environment Variables

| Variable | Description | Required | Default |
|----------|-------------|----------|---------|
| `REACT_APP_API_URL` | Frontend API endpoint | Yes | From root config |
| `REACT_APP_API_KEY` | Frontend API key | Yes | From root config |
| `REACT_APP_ENVIRONMENT` | Environment name | No | `development` |
| `REACT_APP_DEBUG` | Frontend debug mode | No | `false` |
| `GENERATE_SOURCEMAP` | Generate source maps | No | `true` |

---

**Remember: Never commit real API URLs or keys to version control!** 🔒