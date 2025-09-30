# AWS Frontend Deployment Guide

This guide explains how to deploy the React frontend to AWS using S3 + CloudFront.

## Prerequisites

1. **AWS CLI installed and configured**
   ```bash
   aws configure
   ```

2. **Node.js and npm installed**

3. **AWS Account with appropriate permissions**
   - S3 bucket creation and management
   - CloudFront distribution management
   - IAM permissions for deployment

## Deployment Options

### Option 1: Simple S3 Static Website (Recommended for development)

```bash
# Make the script executable
chmod +x deploy.sh

# Run deployment
./deploy.sh
```

This will:
- Build the React app for production
- Create S3 bucket for static hosting
- Upload files to S3
- Configure public access
- Provide website URL

### Option 2: S3 + CloudFront (Recommended for production)

```bash
# Install dependencies for advanced deployment
npm install aws-sdk mime-types

# Run advanced deployment
node aws-deploy.js
```

This will:
- Build the React app for production
- Create/update S3 bucket
- Create/update CloudFront distribution
- Upload files with proper caching headers
- Invalidate CloudFront cache
- Provide HTTPS URL

## Configuration

### Environment Variables

The frontend automatically detects the environment:

- **Development**: Uses `http://localhost:8000`
- **Production**: Uses `REACT_APP_API_URL` or defaults to API Gateway URL

### API Gateway URL

To use an API URL:
```bash
export REACT_APP_API_URL=https://your-api-gateway-url.com
```

## Deployment Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   CloudFront    │    │    S3 Bucket     │    │  API Gateway    │
│   (CDN/HTTPS)   │───▶│  (Static Files)  │    │   (Backend)     │
└─────────────────┘    └──────────────────┘    └─────────────────┘
         │                                               │
         ▼                                               ▼
┌─────────────────┐                            ┌─────────────────┐
│     Users       │                            │ Lambda Functions│
│  (React App)    │◀───────────────────────────│   (APIs)        │
└─────────────────┘                            └─────────────────┘
```

## URLs After Deployment

### S3 Static Website
- **URL**: `http://llm-investing-coach-frontend.s3-website-us-east-1.amazonaws.com`
- **Protocol**: HTTP only
- **Performance**: Basic
- **Cost**: Low

### CloudFront Distribution
- **URL**: `https://d1234567890.cloudfront.net` (auto-generated)
- **Protocol**: HTTPS
- **Performance**: Global CDN
- **Cost**: Higher but better performance

## Testing the Deployment

1. **Access the frontend URL**
2. **Check browser console for API calls**
3. **Verify data loads from API Gateway**
4. **Test all major features**

## Troubleshooting

### Common Issues

1. **CORS Errors**
   - Ensure API Gateway has CORS enabled
   - Check that frontend domain is allowed

2. **404 Errors on Refresh**
   - S3: Configure error document to `index.html`
   - CloudFront: Add custom error response for 404 → 200

3. **API Connection Issues**
   - Verify `REACT_APP_API_URL` is correct
   - Check API Gateway is accessible
   - Ensure Lambda functions are deployed

### Debugging

```bash
# Check S3 bucket contents
aws s3 ls s3://your-bucket-name --recursive

# Check CloudFront distributions
aws cloudfront list-distributions

# Test API directly
curl https://your-api-gateway-url.execute-api.us-east-1.amazonaws.com/dev/synthetic?action=health_check
```

## Custom Domain (Optional)

To use a custom domain like `app.yourdomain.com`:

1. **Register domain in Route 53**
2. **Create SSL certificate in ACM**
3. **Update CloudFront distribution**
4. **Create Route 53 alias record**

## Cost Optimization

- **S3**: ~$0.023 per GB stored
- **CloudFront**: ~$0.085 per GB transferred
- **API Gateway**: ~$3.50 per million requests
- **Lambda**: ~$0.20 per million requests

## Security Considerations

- Frontend is public (static files)
- API authentication handled by backend
- Use HTTPS in production (CloudFront)
- Consider WAF for additional protection

## Monitoring

- **CloudWatch**: Monitor API Gateway and Lambda metrics
- **S3 Access Logs**: Track frontend usage
- **CloudFront Logs**: Analyze global traffic patterns