# Performance Analytics Shared Domain Package

This package contains lightweight domain models, services, and utilities optimized for AWS Lambda functions in the Performance Analytics feature.

## Overview

The shared package provides:

- **Domain Models**: Lightweight versions of Portfolio, BehavioralAttribution, and SyntheticPortfolio models
- **Services**: Market data and position calculation services optimized for Lambda
- **Utilities**: DynamoDB serialization, error handling, logging, and validation utilities

## Key Features

- **Lambda Optimized**: Minimal dependencies and fast cold start times
- **DynamoDB Compatible**: Built-in serialization/deserialization for DynamoDB
- **Type Safe**: Full Pydantic model validation with type hints
- **Error Handling**: Standardized error handling and response formatting
- **Structured Logging**: CloudWatch-optimized logging with structured JSON output

## Usage

### Domain Models

```python
from backend.shared.domain import Portfolio, Position, BehavioralAttribution

# Create a position
position = Position(
    ticker="AAPL",
    shares=100,
    avg_cost=150.0,
    total_invested=15000.0,
    current_price=155.0
)

# Convert to DynamoDB format
dynamodb_item = position.to_dynamodb_item()

# Create from DynamoDB item
position = Position.from_dynamodb_item(dynamodb_item)
```

### Services

```python
from backend.shared.services import LambdaMarketDataService, LambdaPositionCalculator

# Market data service
market_service = LambdaMarketDataService("market-data-table")
price = await market_service.get_current_price("AAPL")

# Position calculator
calculator = LambdaPositionCalculator()
weights = calculator.calculate_portfolio_weights(portfolio)
```

### Utilities

```python
from backend.shared.utils import (
    LambdaErrorHandler, 
    LambdaLogger, 
    LambdaValidator,
    DynamoDBSerializer
)

# Error handling
error_handler = LambdaErrorHandler("my-function")
response = error_handler.create_success_response(data)

# Logging
logger = LambdaLogger("my-function")
logger.info("Processing started", context={"user_id": "123"})

# Validation
validator = LambdaValidator()
portfolio_id = validator.validate_portfolio_id(event["portfolio_id"])

# DynamoDB serialization
serializer = DynamoDBSerializer()
dynamodb_item = serializer.prepare_item_for_dynamodb(data)
```

## Installation

This package is designed to be deployed as an AWS Lambda Layer:

```bash
# Build the package
python setup.py bdist_wheel

# Create Lambda layer
zip -r shared-domain-layer.zip .
```

## Dependencies

- **pydantic**: Data validation and serialization
- **boto3**: AWS SDK for Python
- **botocore**: Low-level AWS service access

## Architecture

The package follows clean architecture principles:

```
backend/shared/
├── domain/           # Domain models and value objects
├── services/         # Application services
├── utils/           # Infrastructure utilities
├── setup.py         # Package configuration
└── requirements.txt # Dependencies
```

## Performance Considerations

- **Minimal Dependencies**: Only essential packages to reduce cold start time
- **Lazy Loading**: Services and utilities are loaded on-demand
- **Memory Efficient**: Optimized data structures for Lambda memory constraints
- **Fast Serialization**: Efficient DynamoDB serialization/deserialization

## Testing

The shared package is tested through the main application test suite. All models include comprehensive validation and error handling.

## Version History

- **1.0.0**: Initial release with core domain models and utilities