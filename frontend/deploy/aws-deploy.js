#!/usr/bin/env node
/**
 * AWS S3 + CloudFront deployment script for React frontend
 * 
 * This script:
 * 1. Builds the React app for production
 * 2. Creates/updates S3 bucket for static hosting
 * 3. Creates/updates CloudFront distribution
 * 4. Uploads build files to S3
 * 5. Invalidates CloudFront cache
 */

const AWS = require('aws-sdk');
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');
const mime = require('mime-types');

// Configuration
const CONFIG = {
  bucketName: 'llm-investing-coach-frontend',
  region: 'us-east-1',
  distributionComment: 'LLM Investing Coach Frontend Distribution',
  apiGatewayUrl: process.env.REACT_APP_API_URL || 'https://your-api-gateway-id.execute-api.your-region.amazonaws.com/dev',
  buildDir: path.join(__dirname, '..', 'build'),
  indexDocument: 'index.html',
  errorDocument: 'index.html' // For SPA routing
};

// Initialize AWS SDK
AWS.config.update({ region: CONFIG.region });
const s3 = new AWS.S3();
const cloudfront = new AWS.CloudFront();

class FrontendDeployer {
  constructor() {
    this.distributionId = null;
    this.bucketExists = false;
  }

  async deploy() {
    console.log('🚀 Starting AWS Frontend Deployment');
    console.log('=' * 50);

    try {
      // Step 1: Build the React app
      await this.buildReactApp();

      // Step 2: Setup S3 bucket
      await this.setupS3Bucket();

      // Step 3: Setup CloudFront distribution
      await this.setupCloudFront();

      // Step 4: Upload files to S3
      await this.uploadToS3();

      // Step 5: Invalidate CloudFront cache
      await this.invalidateCloudFront();

      console.log('\\n🎉 Deployment completed successfully!');
      console.log(`📱 Frontend URL: https://${await this.getCloudFrontDomain()}`);
      console.log(`🔗 API Gateway: ${CONFIG.apiGatewayUrl}`);

    } catch (error) {
      console.error('❌ Deployment failed:', error.message);
      process.exit(1);
    }
  }

  async buildReactApp() {
    console.log('📦 Building React app for production...');
    
    try {
      // Set environment variables for production build
      process.env.REACT_APP_API_URL = CONFIG.apiGatewayUrl;
      process.env.NODE_ENV = 'production';
      
      // Build the app
      execSync('npm run build', { 
        cwd: path.join(__dirname, '..'),
        stdio: 'inherit' 
      });
      
      console.log('✅ React app built successfully');
    } catch (error) {
      throw new Error(`Build failed: ${error.message}`);
    }
  }

  async setupS3Bucket() {
    console.log(`🪣 Setting up S3 bucket: ${CONFIG.bucketName}`);

    try {
      // Check if bucket exists
      await s3.headBucket({ Bucket: CONFIG.bucketName }).promise();
      console.log('✅ S3 bucket already exists');
      this.bucketExists = true;
    } catch (error) {
      if (error.statusCode === 404) {
        // Create bucket
        await this.createS3Bucket();
      } else {
        throw error;
      }
    }

    // Configure bucket for static website hosting
    await this.configureS3Website();
  }

  async createS3Bucket() {
    console.log('📦 Creating S3 bucket...');

    const bucketParams = {
      Bucket: CONFIG.bucketName
    };

    // Only add CreateBucketConfiguration for regions other than us-east-1
    if (CONFIG.region !== 'us-east-1') {
      bucketParams.CreateBucketConfiguration = {
        LocationConstraint: CONFIG.region
      };
    }

    await s3.createBucket(bucketParams).promise();
    console.log('✅ S3 bucket created');
  }

  async configureS3Website() {
    console.log('🌐 Configuring S3 for static website hosting...');

    // Configure website hosting
    const websiteParams = {
      Bucket: CONFIG.bucketName,
      WebsiteConfiguration: {
        IndexDocument: { Suffix: CONFIG.indexDocument },
        ErrorDocument: { Key: CONFIG.errorDocument }
      }
    };

    await s3.putBucketWebsite(websiteParams).promise();

    // Set bucket policy for public read access
    const bucketPolicy = {
      Version: '2012-10-17',
      Statement: [
        {
          Sid: 'PublicReadGetObject',
          Effect: 'Allow',
          Principal: '*',
          Action: 's3:GetObject',
          Resource: `arn:aws:s3:::${CONFIG.bucketName}/*`
        }
      ]
    };

    await s3.putBucketPolicy({
      Bucket: CONFIG.bucketName,
      Policy: JSON.stringify(bucketPolicy)
    }).promise();

    console.log('✅ S3 website configuration completed');
  }

  async setupCloudFront() {
    console.log('☁️ Setting up CloudFront distribution...');

    try {
      // Check if distribution already exists
      const distributions = await cloudfront.listDistributions().promise();
      const existingDist = distributions.DistributionList.Items.find(
        dist => dist.Comment === CONFIG.distributionComment
      );

      if (existingDist) {
        this.distributionId = existingDist.Id;
        console.log(`✅ Using existing CloudFront distribution: ${this.distributionId}`);
      } else {
        await this.createCloudFrontDistribution();
      }
    } catch (error) {
      throw new Error(`CloudFront setup failed: ${error.message}`);
    }
  }

  async createCloudFrontDistribution() {
    console.log('🌍 Creating CloudFront distribution...');

    const distributionConfig = {
      CallerReference: Date.now().toString(),
      Comment: CONFIG.distributionComment,
      DefaultCacheBehavior: {
        TargetOriginId: 'S3Origin',
        ViewerProtocolPolicy: 'redirect-to-https',
        TrustedSigners: {
          Enabled: false,
          Quantity: 0
        },
        ForwardedValues: {
          QueryString: false,
          Cookies: { Forward: 'none' }
        },
        MinTTL: 0,
        DefaultTTL: 86400,
        MaxTTL: 31536000
      },
      Origins: {
        Quantity: 1,
        Items: [
          {
            Id: 'S3Origin',
            DomainName: `${CONFIG.bucketName}.s3-website-${CONFIG.region}.amazonaws.com`,
            CustomOriginConfig: {
              HTTPPort: 80,
              HTTPSPort: 443,
              OriginProtocolPolicy: 'http-only'
            }
          }
        ]
      },
      Enabled: true,
      DefaultRootObject: 'index.html',
      CustomErrorResponses: {
        Quantity: 1,
        Items: [
          {
            ErrorCode: 404,
            ResponsePagePath: '/index.html',
            ResponseCode: '200',
            ErrorCachingMinTTL: 300
          }
        ]
      },
      PriceClass: 'PriceClass_100' // Use only US, Canada, and Europe edge locations
    };

    const result = await cloudfront.createDistribution({
      DistributionConfig: distributionConfig
    }).promise();

    this.distributionId = result.Distribution.Id;
    console.log(`✅ CloudFront distribution created: ${this.distributionId}`);
    console.log('⏳ Distribution deployment may take 10-15 minutes...');
  }

  async uploadToS3() {
    console.log('📤 Uploading files to S3...');

    const uploadFile = async (filePath, key) => {
      const fileContent = fs.readFileSync(filePath);
      const contentType = mime.lookup(filePath) || 'application/octet-stream';

      const uploadParams = {
        Bucket: CONFIG.bucketName,
        Key: key,
        Body: fileContent,
        ContentType: contentType,
        CacheControl: key.includes('static/') ? 'max-age=31536000' : 'max-age=0'
      };

      await s3.upload(uploadParams).promise();
    };

    const uploadDirectory = async (dirPath, prefix = '') => {
      const items = fs.readdirSync(dirPath);

      for (const item of items) {
        const itemPath = path.join(dirPath, item);
        const key = prefix ? `${prefix}/${item}` : item;

        if (fs.statSync(itemPath).isDirectory()) {
          await uploadDirectory(itemPath, key);
        } else {
          await uploadFile(itemPath, key);
          console.log(`  ✅ Uploaded: ${key}`);
        }
      }
    };

    await uploadDirectory(CONFIG.buildDir);
    console.log('✅ All files uploaded to S3');
  }

  async invalidateCloudFront() {
    if (!this.distributionId) {
      console.log('⚠️ No CloudFront distribution to invalidate');
      return;
    }

    console.log('🔄 Invalidating CloudFront cache...');

    const invalidationParams = {
      DistributionId: this.distributionId,
      InvalidationBatch: {
        CallerReference: Date.now().toString(),
        Paths: {
          Quantity: 1,
          Items: ['/*']
        }
      }
    };

    await cloudfront.createInvalidation(invalidationParams).promise();
    console.log('✅ CloudFront cache invalidation initiated');
  }

  async getCloudFrontDomain() {
    if (!this.distributionId) return 'Not available';

    try {
      const distribution = await cloudfront.getDistribution({
        Id: this.distributionId
      }).promise();

      return distribution.Distribution.DomainName;
    } catch (error) {
      return 'Error retrieving domain';
    }
  }
}

// Run deployment if called directly
if (require.main === module) {
  const deployer = new FrontendDeployer();
  deployer.deploy();
}

module.exports = FrontendDeployer;