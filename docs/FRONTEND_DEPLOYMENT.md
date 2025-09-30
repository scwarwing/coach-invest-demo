# Frontend Deployment to AWS

## Overview

This guide provides multiple options for deploying the React frontend to AWS, creating a complete full-stack application that leverages our deployed APIs.

## Architecture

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

## Deployment Options

### Option 1: Quick S3 Static Website (Recommended for testing)

```bash
cd frontend
npm run deploy:aws
```

**Features:**
- ✅ Simple and fast deployment
- ✅ Low cost (~$0.023/GB)
- ✅ Automatic build and upload
- ❌ HTTP only (no HTTPS)
- ❌ No global CDN

**Result:** `http://llm-investing-coach-frontend.s3-website-us-east-1.amazonaws.com`

### Option 2: S3 + CloudFront (Recommended for production)

```bash
cd frontend
npm install aws-sdk mime-types
npm run deploy:aws-advanced
```

**Features:**
- ✅ HTTPS enabled
- ✅ Global CDN performance
- ✅ Custom error handling for SPA
- ✅ Optimized caching
- ❌ Higher cost
- ❌ 10-15 min deployment time

**Result:** `https://d1234567890.cloudfront.net`

### Option 3: Manual Deployment

```bash
cd frontend
npm run build:production
aws s3 sync build/ s3://your-bucket-name --delete
```

## Prerequisites

1. **AWS CLI configured**
   ```bash
   aws configure
   # Enter your AWS Access Key, Secret Key, Region (us-east-1)
   ```

2. **Required AWS permissions:**
   - S3: CreateBucket, PutObject, PutBucketPolicy, PutBucketWebsite
   - CloudFront: CreateDistribution, CreateInvalidation (for advanced option)

3. **Node.js and npm installed**

## Configuration

### Environment Variables

The frontend automatically uses the correct API URL based on environment:

- **Development:** `http://localhost:8000`
- **Production:** `https://your-custom-api-url.com`

### Custom API URL and API Key

To use a different API Gateway URL and API key:

```bash
export REACT_APP_API_URL=https://your-custom-api-url.com
export REACT_APP_API_KEY=your-aws-api-gateway-key
npm run build
```

## Step-by-Step Deployment

### 1. Prepare for Deployment

```bash
# Navigate to frontend directory
cd frontend

# Install dependencies (if not already done)
npm install

# Run tests and validation
npm run validate
```

### 2. Choose Deployment Method

**For quick testing:**
```bash
npm run deploy:aws
```

**For production:**
```bash
npm install aws-sdk mime-types
npm run deploy:aws-advanced
```

### 3. Verify Deployment

```bash
# Run verification tests
cd ..
uv run test_frontend_deployment.py
```

## Expected Results

### Successful Deployment Output

```
🚀 Starting AWS Frontend Deployment
==================================
📦 Building React app for production...
🪣 Setting up S3 bucket: llm-investing-coach-frontend
✅ S3 bucket created
🌐 Configuring S3 for static website hosting...
🔓 Setting bucket policy for public access...
📤 Uploading files to S3...
  ✅ Uploaded: index.html
  ✅ Uploaded: static/css/main.abc123.css
  ✅ Uploaded: static/js/main.def456.js
  ...

🎉 Deployment completed successfully!
📱 Frontend URL: http://your-s3-url.com
🔗 API Gateway: https://your-custom-api-url.com
```

### Frontend Features Available

Once deployed, the frontend will have access to all our optimized APIs:

1. **Synthetic Portfolio Management**
   - Create equal-weighted, market-cap-weighted, or custom portfolios
   - View portfolio performance metrics
   - Analyze risk and return characteristics

2. **Portfolio Snapshots**
   - Historical performance data (1090+ snapshots)
   - Optimized data transfer (only essential fields)
   - Real-time pagination support

3. **Position Analytics**
   - Individual position tracking
   - Transaction history
   - Performance attribution

4. **Market Data Integration**
   - Real-time price feeds
   - Historical data analysis
   - No fallback prices (authentic data only)

## Testing the Deployment

### 1. Automated Testing

```bash
uv run test_frontend_deployment.py
```

This will verify:
- ✅ Frontend accessibility
- ✅ API Gateway connectivity
- ✅ CORS configuration
- ✅ Sample API calls

### 2. Manual Testing

1. **Open the frontend URL in browser**
2. **Check browser console for errors**
3. **Test key features:**
   - Portfolio creation
   - Data visualization
   - API data loading
   - Navigation between pages

### 3. Performance Testing

```bash
# Test API response times
curl -w "@curl-format.txt" -o /dev/null -s "https://your-api-gateway-url/dev/synthetic?action=health_check"
```

## Troubleshooting

### Common Issues

1. **CORS Errors**
   ```
   Access to fetch at 'https://api...' from origin 'http://bucket...' has been blocked by CORS policy
   ```
   **Solution:** Ensure API Gateway has CORS enabled for all endpoints

2. **404 on Page Refresh**
   ```
   The specified key does not exist
   ```
   **Solution:** S3 error document is configured to `index.html` for SPA routing

3. **Build Failures**
   ```
   npm run build failed
   ```
   **Solution:** Check TypeScript errors and fix before deployment

4. **AWS Permission Errors**
   ```
   AccessDenied: User is not authorized to perform: s3:CreateBucket
   ```
   **Solution:** Ensure AWS user has required S3 and CloudFront permissions

### Debug Commands

```bash
# Check S3 bucket contents
aws s3 ls {your_s3_url} --recursive

# Test API directly
curl "https://your-custom-api-url.com/synthetic?action=health_check"

# Check CloudFront distributions
aws cloudfront list-distributions --query 'DistributionList.Items[*].[Id,DomainName,Comment]'
```

## Cost Estimation

### S3 Static Website
- **Storage:** ~$0.023 per GB per month
- **Requests:** ~$0.0004 per 1,000 requests
- **Data Transfer:** ~$0.09 per GB

### S3 + CloudFront
- **S3 Storage:** ~$0.023 per GB per month
- **CloudFront:** ~$0.085 per GB transferred
- **Requests:** ~$0.0075 per 10,000 requests

**Estimated monthly cost for typical usage:** $5-20

## Security Considerations

- ✅ Frontend files are public (static assets)
- ✅ API authentication via AWS API Gateway API keys
- ✅ HTTPS in production (CloudFront)
- ✅ API key included in build (not sensitive for client-side apps)
- ✅ Rate limiting and monitoring via AWS Usage Plans
- ⚠️ Consider WAF for additional protection

## Next Steps

1. **Custom Domain Setup**
   - Register domain in Route 53
   - Create SSL certificate in ACM
   - Configure CloudFront with custom domain

2. **CI/CD Pipeline**
   - GitHub Actions for automated deployment
   - Staging and production environments
   - Automated testing

3. **Monitoring**
   - CloudWatch for API metrics
   - Real User Monitoring (RUM)
   - Error tracking and alerting

4. **Performance Optimization**
   - Code splitting
   - Lazy loading
   - Service worker for caching

## Support

If you encounter issues:

1. **Check the troubleshooting section above**
2. **Run the verification script:** `uv run test_frontend_deployment.py`
3. **Review AWS CloudWatch logs**
4. **Test API endpoints directly**

The deployment creates a complete full-stack application with optimized APIs and a responsive React frontend, ready for production use.