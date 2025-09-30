# AWS API Gateway API Key Setup Guide

## Overview

Since you've already enabled API keys on AWS API Gateway, this guide explains how to properly configure and use them with the frontend deployment.

## AWS API Gateway API Key Configuration

### 1. Verify API Key is Required

In your API Gateway console, ensure that:
- ✅ API Key Required is set to `true` for all methods
- ✅ Usage Plan is created and associated with API keys
- ✅ API keys are generated and active

### 2. Get Your API Key

1. Go to AWS API Gateway Console
2. Navigate to **API Keys** section
3. Find your API key and copy the **API key value**

## Frontend Configuration

### 1. Update Environment Variables

```bash
# frontend/.env.production
REACT_APP_API_URL=your
REACT_APP_API_KEY=your-actual-api-key-here
```

### 2. Frontend API Client

The API client is already configured to use the API key:

```typescript
// frontend/src/services/api.ts
api.interceptors.request.use(config => {
  const apiKey = process.env.REACT_APP_API_KEY || localStorage.getItem('api_key');
  if (apiKey) {
    config.headers['X-API-Key'] = apiKey;
  }
  return config;
});
```

## Deployment Options

### Option 1: Environment Variable (Recommended)

```bash
cd frontend
export REACT_APP_API_KEY=your-actual-api-key-here
npm run build
npm run deploy:aws
```

### Option 2: Update .env.production File

```bash
# Edit frontend/.env.production
REACT_APP_API_KEY=your-actual-api-key-here

# Then deploy
npm run deploy:aws
```

### Option 3: Runtime Configuration

For dynamic API key configuration, you can also set it at runtime:

```javascript
// In your React app
localStorage.setItem('api_key', 'your-actual-api-key-here');
```

## Testing API Key Authentication

### 1. Test Without API Key (Should Fail)

```bash
curl "https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev/synthetic?action=health_check"
```

Expected response:
```json
{
  "message": "Forbidden"
}
```

### 2. Test With API Key (Should Succeed)

```bash
curl -H "X-API-Key: your-actual-api-key-here" \
  "https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev/synthetic?action=health_check"
```

Expected response:
```json
{
  "success": true,
  "data": {
    "service": "synthetic-portfolio-pipeline-handler",
    "status": "healthy"
  }
}
```

## Security Benefits of AWS API Gateway API Keys

### ✅ Advantages
- **Built-in AWS Security**: Managed by AWS infrastructure
- **Usage Plans**: Rate limiting and throttling built-in
- **Monitoring**: CloudWatch metrics for API usage
- **Easy Management**: Create, rotate, and revoke keys via console
- **No Custom Code**: No need for custom authentication logic

### ✅ Features
- **Rate Limiting**: Automatic throttling based on usage plans
- **Monitoring**: Track API usage per key
- **Quotas**: Set daily/monthly usage limits
- **Multiple Keys**: Support multiple applications/users
- **Easy Rotation**: Generate new keys without code changes

## Usage Plans and Rate Limiting

Your API Gateway should have usage plans configured:

1. **Basic Plan**: 1,000 requests/day, 10 requests/second
2. **Premium Plan**: 10,000 requests/day, 50 requests/second

## Frontend Deployment with API Key

### Secure Deployment Script

```bash
#!/bin/bash
# frontend/deploy/deploy-secure.sh

# Check if API key is provided
if [ -z "$REACT_APP_API_KEY" ]; then
    echo "❌ Error: REACT_APP_API_KEY environment variable is required"
    echo "Usage: REACT_APP_API_KEY=your-key ./deploy-secure.sh"
    exit 1
fi

echo "🔑 Deploying with API key authentication..."
echo "🔒 API Key: ${REACT_APP_API_KEY:0:8}..." # Show only first 8 chars

# Build with API key
npm run build

# Deploy to S3
aws s3 sync build/ {your_s3_url} --delete

echo "✅ Deployment completed with API key authentication"
```

Usage:
```bash
chmod +x frontend/deploy/deploy-secure.sh
REACT_APP_API_KEY=your-actual-key ./deploy-secure.sh
```

## Monitoring and Troubleshooting

### CloudWatch Metrics

Monitor these metrics in CloudWatch:
- **4XXError**: Failed requests (likely missing/invalid API key)
- **Count**: Total API requests
- **Latency**: Response times
- **ThrottleCount**: Rate-limited requests

### Common Issues

1. **403 Forbidden**
   - Missing `X-API-Key` header
   - Invalid API key
   - API key not associated with usage plan

2. **429 Too Many Requests**
   - Rate limit exceeded
   - Check usage plan limits

3. **Frontend Not Working**
   - Check browser console for API errors
   - Verify `REACT_APP_API_KEY` is set correctly
   - Ensure API key is included in requests

### Debug Commands

```bash
# Test API key directly
curl -H "X-API-Key: your-key" \
  "https://your-api-gateway-url/synthetic?action=health_check"

# Check if API key is in frontend build
grep -r "X-API-Key" frontend/build/

# Verify environment variable
echo $REACT_APP_API_KEY
```

## Best Practices

### ✅ Security
- **Don't commit API keys** to version control
- **Use environment variables** for API key storage
- **Rotate keys regularly** (monthly/quarterly)
- **Monitor usage** for unusual patterns
- **Use different keys** for different environments

### ✅ Development
- **Local development**: No API key needed (direct backend)
- **Staging**: Use staging API key
- **Production**: Use production API key
- **Testing**: Use dedicated test API key

## API Key Rotation

When rotating API keys:

1. **Generate new key** in AWS console
2. **Update environment variables**
3. **Redeploy frontend** with new key
4. **Test functionality**
5. **Deactivate old key** after verification

## Cost Optimization

AWS API Gateway API keys are included in API Gateway pricing:
- **Free tier**: 1 million API calls per month
- **Paid tier**: $3.50 per million API calls
- **No additional cost** for API key management

## Summary

✅ **AWS API Gateway API Keys provide:**
- Built-in authentication and authorization
- Rate limiting and usage monitoring
- Easy key management and rotation
- No custom authentication code required
- CloudWatch integration for monitoring

Your APIs are now secured with AWS-managed API keys, providing enterprise-grade security without custom authentication logic! 🔒