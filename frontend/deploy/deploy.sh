#!/bin/bash
# AWS S3 + CloudFront deployment script for React frontend

set -e

# Configuration
BUCKET_NAME="llm-investing-coach-frontend"
REGION="us-east-1"
API_GATEWAY_URL="${REACT_APP_API_URL:-https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev}"
BUILD_DIR="../build"

echo "🚀 Starting AWS Frontend Deployment"
echo "=================================="

# Step 1: Build the React app
echo "📦 Building React app for production..."
cd ..
export REACT_APP_API_URL=$API_GATEWAY_URL
export NODE_ENV=production
npm run build
cd deploy

# Step 2: Create S3 bucket if it doesn't exist
echo "🪣 Setting up S3 bucket: $BUCKET_NAME"
if ! aws s3 ls "s3://$BUCKET_NAME" 2>&1 | grep -q 'NoSuchBucket'; then
    echo "✅ S3 bucket already exists"
else
    echo "📦 Creating S3 bucket..."
    aws s3 mb "s3://$BUCKET_NAME" --region $REGION
    echo "✅ S3 bucket created"
fi

# Step 3: Configure S3 for static website hosting
echo "🌐 Configuring S3 for static website hosting..."
aws s3 website "s3://$BUCKET_NAME" --index-document index.html --error-document index.html

# Step 4: Set bucket policy for public read access
echo "🔓 Setting bucket policy for public access..."
cat > bucket-policy.json << EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PublicReadGetObject",
      "Effect": "Allow",
      "Principal": "*",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::$BUCKET_NAME/*"
    }
  ]
}
EOF

aws s3api put-bucket-policy --bucket $BUCKET_NAME --policy file://bucket-policy.json
rm bucket-policy.json

# Step 5: Upload files to S3
echo "📤 Uploading files to S3..."
aws s3 sync $BUILD_DIR "s3://$BUCKET_NAME" --delete --cache-control "max-age=31536000" --exclude "*.html"
aws s3 sync $BUILD_DIR "s3://$BUCKET_NAME" --delete --cache-control "max-age=0" --include "*.html"

# Step 6: Get website URL
WEBSITE_URL="http://$BUCKET_NAME.s3-website-$REGION.amazonaws.com"

echo ""
echo "🎉 Deployment completed successfully!"
echo "📱 Frontend URL: $WEBSITE_URL"
echo "🔗 API Gateway: $API_GATEWAY_URL"
echo ""
echo "📝 Next steps:"
echo "1. Test the frontend at: $WEBSITE_URL"
echo "2. Consider setting up CloudFront for better performance and HTTPS"
echo "3. Configure custom domain if needed"