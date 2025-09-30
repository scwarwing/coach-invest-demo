# 🔒 Security & Configuration Setup Guide

## ⚠️ Important Security Notice

This repository has been configured to protect sensitive API endpoints and credentials. Before using this application, you must configure your own AWS resources.

## 🚀 Quick Setup (Recommended)

### 1. Configure Environment Variables

```bash
# 1. Copy the environment template
cp .env.example .env

# 2. Edit .env with your actual AWS values
nano .env  # or use your preferred editor

# Required values to update:
# AWS_API_GATEWAY_URL=https://your-actual-api-gateway-id.execute-api.us-east-1.amazonaws.com/dev
# AWS_API_GATEWAY_KEY=your-actual-api-key
# AWS_REGION=us-east-1
# AWS_S3_BUCKET=your-frontend-bucket

# 3. Apply configuration to all project files
uv run scripts/dev.py configure
```

This will automatically update all configuration files with your actual values!

### 2. Verify Configuration

```bash
# Check current configuration
uv run scripts/dev.py config

# Validate configuration
uv run scripts/load_env.py validate
```

## 🔧 Environment Variables System

### Centralized Configuration

All configuration is managed through a single `.env` file:

```bash
# .env file (copy from .env.example)
AWS_API_GATEWAY_URL=https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev
AWS_API_GATEWAY_KEY=your-api-gateway-key-here
AWS_REGION=us-east-1
AWS_S3_BUCKET=your-frontend-bucket-name

# These are automatically derived from above
REACT_APP_API_URL=${AWS_API_GATEWAY_URL}
REACT_APP_API_KEY=${AWS_API_GATEWAY_KEY}
REACT_APP_ENVIRONMENT=development
```

### Automatic File Updates

The `uv run scripts/dev.py configure` command automatically updates:

- ✅ `frontend/src/services/api.ts` - API client configuration
- ✅ `frontend/.env.development` - Development environment
- ✅ `frontend/.env.production` - Production environment  
- ✅ `frontend/deploy/*.js` - Deployment scripts
- ✅ `frontend/start-local.*` - Local development scripts
- ✅ All shell scripts and configuration files

## 🛡️ Security Best Practices

### Environment Variables
- ✅ **Never commit** `.env` files to version control
- ✅ **Use the centralized** `.env` file for all configuration
- ✅ **Rotate API keys** regularly (monthly/quarterly)
- ✅ **Use different keys** for development and production
- ✅ **Validate configuration** before deployment

### Git Security
- ✅ **Check .gitignore** includes all environment files
- ✅ **Never commit** API keys or URLs to version control
- ✅ **Use placeholder values** in documentation
- ✅ **Review commits** before pushing

### API Gateway Security
- ✅ **Enable API keys** for all endpoints
- ✅ **Set up usage plans** with rate limiting
- ✅ **Monitor API usage** in CloudWatch
- ✅ **Enable CORS** only for your domains

## 📋 Development Workflow

### Initial Setup
```bash
# 1. Setup development environment
uv run scripts/dev.py setup

# 2. Configure your AWS values
cp .env.example .env
# Edit .env with your actual values

# 3. Apply configuration to all files
uv run scripts/dev.py configure

# 4. Verify configuration
uv run scripts/dev.py config
```

### Daily Development
```bash
# Start frontend development
uv run scripts/dev.py frontend

# Test API endpoints
uv run scripts/dev.py test

# Deploy to AWS
uv run scripts/dev.py deploy
```

## 🔍 Finding Your AWS Values

### API Gateway URL
After deploying the AWS infrastructure:

1. **AWS Console** → API Gateway → Your API → Stages → dev
2. **AWS CLI**: `aws apigateway get-rest-apis`
3. **CloudFormation**: Check the stack outputs

Format: `https://{api-id}.execute-api.{region}.amazonaws.com/{stage}`

### API Gateway Key
1. **AWS Console** → API Gateway → API Keys
2. **Create new key** or use existing
3. **Associate with usage plan**

### S3 Bucket
1. **Create S3 bucket** for frontend hosting
2. **Enable static website hosting**
3. **Configure bucket policy** for public read access

## 🆘 Troubleshooting

### Configuration Issues

```bash
# Check if .env file exists and is valid
uv run scripts/load_env.py validate

# Show current configuration (masked sensitive values)
uv run scripts/dev.py config

# Re-apply configuration to all files
uv run scripts/dev.py configure
```

### Common Problems

1. **404 Errors**: Check your API Gateway URL is correct
2. **403 Forbidden**: Verify your API key is valid and associated with usage plan
3. **CORS Errors**: Ensure CORS is enabled for your domain in API Gateway
4. **Environment Variables**: Check they're loaded correctly with `uv run scripts/dev.py config`

### Debug Commands

```bash
# Test API directly
curl -H "X-API-Key: your-key" "https://your-api-gateway-url/dev/market"

# Check environment variables are loaded
python -c "from scripts.load_env import get_config; print(get_config())"

# Verify frontend build includes correct URL
grep -r "your-api-gateway" frontend/build/ || echo "URLs properly configured"
```

## ✅ Verification Checklist

Before deploying or sharing your code:

- [ ] `.env` file created with actual AWS values
- [ ] Configuration applied with `uv run scripts/dev.py configure`
- [ ] Configuration validated with `uv run scripts/dev.py config`
- [ ] No real API Gateway URLs in committed code
- [ ] No API keys in committed code
- [ ] `.env` files are in `.gitignore`
- [ ] All scripts use environment variables
- [ ] Frontend builds with correct API URL

## 📞 Support

If you encounter issues:

1. **Check this security setup guide**
2. **Verify your AWS infrastructure is deployed**
3. **Validate configuration** with `uv run scripts/load_env.py validate`
4. **Test API endpoints** directly with curl
5. **Check CloudWatch logs** for Lambda function errors

---

**Remember: The centralized `.env` approach keeps all your sensitive configuration in one secure place!** 🔒