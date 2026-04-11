#!/bin/bash

# Usage function
usage() {
  echo "Usage: $0 ENVIRONMENT [-c CLOUDFRONT_DISTRIBUTION_ID]"
  echo ""
  echo "Arguments:"
  echo "  ENVIRONMENT                  Required. Environment to build for (dev)"
  echo ""
  echo "Options:"
  echo "  -c CLOUDFRONT_DISTRIBUTION_ID Optional. CloudFront distribution ID for cache invalidation"
  echo "  -h                           Show this help message"
  echo ""
  echo "Examples:"
  echo "  $0 dev"
  echo "  $0 dev -c E1234567890ABC"
  exit 1
}

# Set the S3 bucket name
S3_BUCKET_NAME="dev-us-east-1-report-generator-db0fd6ae-ui-static"

# Check if at least one argument is provided
if [ $# -eq 0 ]; then
  echo "Error: Environment argument is required"
  usage
fi

# Get the environment from the first positional argument
ENVIRONMENT="$1"
shift  # Remove the first argument so getopts can process the rest

# Initialize variables
CLOUDFRONT_DISTRIBUTION_ID=""

# Parse command line options (after the positional argument)
while getopts "c:h" opt; do
  case ${opt} in
    c)
      CLOUDFRONT_DISTRIBUTION_ID="$OPTARG"
      ;;
    h)
      usage
      ;;
    \?)
      echo "Invalid option: -$OPTARG" >&2
      usage
      ;;
    :)
      echo "Option -$OPTARG requires an argument." >&2
      usage
      ;;
  esac
done

# Validate environment
if [[ ! "$ENVIRONMENT" =~ ^(dev)$ ]]; then
  echo "Error: Environment must be one of: (dev)"
  usage
fi

echo "Building for environment: $ENVIRONMENT"
if [ -n "$CLOUDFRONT_DISTRIBUTION_ID" ]; then
  echo "CloudFront distribution ID: $CLOUDFRONT_DISTRIBUTION_ID"
fi

# Build the UI for the specified environment
case $ENVIRONMENT in
  dev)
    echo "Building for dev environment"
    npm run build:dev
    ;;
esac

# Check if build was successful
if [ $? -ne 0 ]; then
  echo "Error: Build failed"
  exit 1
fi

# Push the UI to the S3 bucket
echo "Uploading to S3 bucket: $S3_BUCKET_NAME"
aws s3 sync dist s3://${S3_BUCKET_NAME}

# Check if S3 sync was successful
if [ $? -ne 0 ]; then
  echo "Error: S3 sync failed"
  exit 1
fi

# Invalidate the CloudFront distribution if an ID is provided
if [ -n "$CLOUDFRONT_DISTRIBUTION_ID" ]; then
  echo "Invalidating CloudFront distribution: $CLOUDFRONT_DISTRIBUTION_ID"
  aws cloudfront create-invalidation --distribution-id ${CLOUDFRONT_DISTRIBUTION_ID} --paths "/*"
  if [ $? -eq 0 ]; then
    echo "CloudFront invalidation started successfully"
  else
    echo "Warning: CloudFront invalidation failed"
  fi
fi

echo "Deployment completed successfully!"
