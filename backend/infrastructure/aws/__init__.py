"""
AWS infrastructure module for Performance Analytics feature.

This module provides AWS resource definitions, deployment scripts, and
configuration for the performance analytics system.
"""

from backend.infrastructure.aws.deploy import AWSDeployer
from backend.infrastructure.aws.dynamodb_schemas import (
    AttributeDefinition,
    BillingMode,
    DynamoDBSchemas,
    GlobalSecondaryIndex,
    KeySchema,
    ProjectionType,
    StreamViewType,
    TableSchema,
    create_table_definition,
)
from backend.infrastructure.aws.lambda_deploy import LambdaDeployer

__all__ = [
    "AWSDeployer",
    "AttributeDefinition",
    "BillingMode",
    "DynamoDBSchemas",
    "GlobalSecondaryIndex",
    "KeySchema",
    "LambdaDeployer",
    "ProjectionType",
    "StreamViewType",
    "TableSchema",
    "create_table_definition",
]
