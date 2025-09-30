"""
DynamoDB table schema definitions for Performance Analytics feature.

This module defines the table schemas, indexes, and configuration for all
DynamoDB tables used in the performance analytics system.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any


class BillingMode(Enum):
    """DynamoDB billing modes."""

    PAY_PER_REQUEST = "PAY_PER_REQUEST"
    PROVISIONED = "PROVISIONED"


class ProjectionType(Enum):
    """DynamoDB GSI projection types."""

    ALL = "ALL"
    KEYS_ONLY = "KEYS_ONLY"
    INCLUDE = "INCLUDE"


class StreamViewType(Enum):
    """DynamoDB stream view types."""

    KEYS_ONLY = "KEYS_ONLY"
    NEW_IMAGE = "NEW_IMAGE"
    OLD_IMAGE = "OLD_IMAGE"
    NEW_AND_OLD_IMAGES = "NEW_AND_OLD_IMAGES"


@dataclass
class AttributeDefinition:
    """DynamoDB attribute definition."""

    attribute_name: str
    attribute_type: str  # S, N, B


@dataclass
class KeySchema:
    """DynamoDB key schema definition."""

    attribute_name: str
    key_type: str  # HASH, RANGE


@dataclass
class GlobalSecondaryIndex:
    """DynamoDB Global Secondary Index definition."""

    index_name: str
    key_schema: list[KeySchema]
    projection_type: ProjectionType
    non_key_attributes: list[str] = None


@dataclass
class TableSchema:
    """DynamoDB table schema definition."""

    table_name: str
    attribute_definitions: list[AttributeDefinition]
    key_schema: list[KeySchema]
    billing_mode: BillingMode = BillingMode.PAY_PER_REQUEST
    global_secondary_indexes: list[GlobalSecondaryIndex] = None
    stream_specification: StreamViewType = None
    point_in_time_recovery: bool = True
    tags: dict[str, str] = None


class DynamoDBSchemas:
    """Container for all DynamoDB table schemas."""

    @staticmethod
    def get_portfolio_snapshots_schema(
        environment: str = "dev", project_name: str = "llm-investing-coach"
    ) -> TableSchema:
        """Get Portfolio Snapshots table schema."""
        return TableSchema(
            table_name=f"{project_name}-{environment}-portfolio-snapshots",
            attribute_definitions=[
                AttributeDefinition("portfolio_id", "S"),
                AttributeDefinition("trading_date", "S"),
                AttributeDefinition("user_id", "S"),
                AttributeDefinition("created_at", "S"),
            ],
            key_schema=[
                KeySchema("portfolio_id", "HASH"),
                KeySchema("trading_date", "RANGE"),
            ],
            global_secondary_indexes=[
                GlobalSecondaryIndex(
                    index_name="UserPortfoliosIndex",
                    key_schema=[
                        KeySchema("user_id", "HASH"),
                        KeySchema("trading_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
                GlobalSecondaryIndex(
                    index_name="UserDateIndex",
                    key_schema=[
                        KeySchema("user_id", "HASH"),
                        KeySchema("created_at", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
            ],
            stream_specification=StreamViewType.NEW_AND_OLD_IMAGES,
            tags={
                "Environment": environment,
                "Project": project_name,
                "Component": "performance-analytics",
            },
        )

    @staticmethod
    def get_synthetic_portfolios_schema(
        environment: str = "dev", project_name: str = "llm-investing-coach"
    ) -> TableSchema:
        """Get Synthetic Portfolios table schema - Updated for latest schema changes."""
        return TableSchema(
            table_name=f"{project_name}-{environment}-synthetic-portfolios",
            attribute_definitions=[
                AttributeDefinition(
                    "synthetic_portfolio_id", "S"
                ),  # Primary key (was 'id')
                AttributeDefinition(
                    "portfolio_id", "S"
                ),  # Added: Links to user portfolio
                AttributeDefinition("user_id", "S"),
                AttributeDefinition("creation_method", "S"),
                AttributeDefinition("created_date", "S"),
            ],
            key_schema=[
                KeySchema("synthetic_portfolio_id", "HASH"),  # Updated from 'id'
            ],
            global_secondary_indexes=[
                GlobalSecondaryIndex(
                    index_name="UserSyntheticPortfoliosIndex",
                    key_schema=[
                        KeySchema("user_id", "HASH"),
                        KeySchema("created_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
                GlobalSecondaryIndex(
                    index_name="PortfolioMappingIndex",  # New: Find synthetic portfolios by user portfolio
                    key_schema=[
                        KeySchema("portfolio_id", "HASH"),
                        KeySchema("created_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
                GlobalSecondaryIndex(
                    index_name="CreationMethodIndex",
                    key_schema=[
                        KeySchema("creation_method", "HASH"),
                        KeySchema("created_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
            ],
            tags={
                "Environment": environment,
                "Project": project_name,
                "Component": "performance-analytics",
            },
        )

    @staticmethod
    def get_synthetic_portfolio_snapshots_schema(
        environment: str = "dev", project_name: str = "llm-investing-coach"
    ) -> TableSchema:
        """Get Synthetic Portfolio Snapshots table schema - Uses trading_date consistently."""
        return TableSchema(
            table_name=f"{project_name}-{environment}-synthetic-portfolio-snapshots",
            attribute_definitions=[
                AttributeDefinition("synthetic_portfolio_id", "S"),  # Primary key
                AttributeDefinition(
                    "trading_date", "S"
                ),  # Sort key - consistent with existing table
                AttributeDefinition(
                    "portfolio_id", "S"
                ),  # Added: Links to user portfolio
                AttributeDefinition("user_id", "S"),
                AttributeDefinition(
                    "creation_method", "S"
                ),  # Added: For filtering by method
            ],
            key_schema=[
                KeySchema("synthetic_portfolio_id", "HASH"),
                KeySchema("trading_date", "RANGE"),
            ],
            global_secondary_indexes=[
                GlobalSecondaryIndex(
                    index_name="UserSnapshotsIndex",
                    key_schema=[
                        KeySchema("user_id", "HASH"),
                        KeySchema("trading_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
                GlobalSecondaryIndex(
                    index_name="PortfolioSnapshotsIndex",  # New: Find snapshots by user portfolio
                    key_schema=[
                        KeySchema("portfolio_id", "HASH"),
                        KeySchema("trading_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
                GlobalSecondaryIndex(
                    index_name="MethodSnapshotsIndex",  # New: Find snapshots by creation method
                    key_schema=[
                        KeySchema("creation_method", "HASH"),
                        KeySchema("trading_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
            ],
            tags={
                "Environment": environment,
                "Project": project_name,
                "Component": "performance-analytics",
            },
        )

    @staticmethod
    def get_market_data_schema(
        environment: str = "dev", project_name: str = "llm-investing-coach"
    ) -> TableSchema:
        """Get Market Data table schema."""
        return TableSchema(
            table_name=f"{project_name}-{environment}-market-data",
            attribute_definitions=[
                AttributeDefinition("ticker", "S"),
                AttributeDefinition("trading_date", "S"),
                AttributeDefinition("data_type", "S"),
            ],
            key_schema=[
                KeySchema("ticker", "HASH"),
                KeySchema("trading_date", "RANGE"),
            ],
            global_secondary_indexes=[
                GlobalSecondaryIndex(
                    index_name="DataTypeIndex",
                    key_schema=[
                        KeySchema("data_type", "HASH"),
                        KeySchema("trading_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
                GlobalSecondaryIndex(
                    index_name="TradingDateIndex",
                    key_schema=[
                        KeySchema("trading_date", "HASH"),
                        KeySchema("ticker", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
            ],
            tags={
                "Environment": environment,
                "Project": project_name,
                "Component": "performance-analytics",
            },
        )

    @staticmethod
    def get_behavioral_attribution_schema(
        environment: str = "dev", project_name: str = "llm-investing-coach"
    ) -> TableSchema:
        """Get Behavioral Attribution table schema."""
        return TableSchema(
            table_name=f"{project_name}-{environment}-behavioral-attribution",
            attribute_definitions=[
                AttributeDefinition("portfolio_id", "S"),
                AttributeDefinition("analysis_date", "S"),
                AttributeDefinition("user_id", "S"),
                AttributeDefinition("analysis_period", "S"),
            ],
            key_schema=[
                KeySchema("portfolio_id", "HASH"),
                KeySchema("analysis_date", "RANGE"),
            ],
            global_secondary_indexes=[
                GlobalSecondaryIndex(
                    index_name="UserAttributionIndex",
                    key_schema=[
                        KeySchema("user_id", "HASH"),
                        KeySchema("analysis_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
                GlobalSecondaryIndex(
                    index_name="PeriodAnalysisIndex",
                    key_schema=[
                        KeySchema("analysis_period", "HASH"),
                        KeySchema("analysis_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
            ],
            stream_specification=StreamViewType.NEW_AND_OLD_IMAGES,
            tags={
                "Environment": environment,
                "Project": project_name,
                "Component": "performance-analytics",
            },
        )

    @staticmethod
    def get_portfolios_schema(
        environment: str = "dev", project_name: str = "llm-investing-coach"
    ) -> TableSchema:
        """Get Portfolios table schema for latest portfolio snapshots."""
        return TableSchema(
            table_name=f"{project_name}-{environment}-portfolios",
            attribute_definitions=[
                AttributeDefinition("portfolio_id", "S"),
                AttributeDefinition("user_id", "S"),
                AttributeDefinition("last_updated", "S"),
            ],
            key_schema=[
                KeySchema("portfolio_id", "HASH"),
            ],
            global_secondary_indexes=[
                GlobalSecondaryIndex(
                    index_name="UserPortfoliosIndex",
                    key_schema=[
                        KeySchema("user_id", "HASH"),
                        KeySchema("last_updated", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
            ],
            tags={
                "Environment": environment,
                "Project": project_name,
                "Component": "performance-analytics",
            },
        )

    @staticmethod
    def get_position_snapshots_schema(
        environment: str = "dev", project_name: str = "llm-investing-coach"
    ) -> TableSchema:
        """Get Position Snapshots table schema with correct composite key structure."""
        return TableSchema(
            table_name=f"{project_name}-{environment}-position-snapshots",
            attribute_definitions=[
                AttributeDefinition(
                    "portfolio_ticker_key", "S"
                ),  # Composite key: portfolio_id#ticker
                AttributeDefinition("trading_date", "S"),
                AttributeDefinition("portfolio_id", "S"),
                AttributeDefinition("ticker", "S"),
            ],
            key_schema=[
                KeySchema("portfolio_ticker_key", "HASH"),  # Primary key
                KeySchema("trading_date", "RANGE"),
            ],
            global_secondary_indexes=[
                GlobalSecondaryIndex(
                    index_name="portfolio-date-index",
                    key_schema=[
                        KeySchema("portfolio_id", "HASH"),
                        KeySchema("trading_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
                GlobalSecondaryIndex(
                    index_name="ticker-date-index",
                    key_schema=[
                        KeySchema("ticker", "HASH"),
                        KeySchema("trading_date", "RANGE"),
                    ],
                    projection_type=ProjectionType.ALL,
                ),
            ],
            tags={
                "Environment": environment,
                "Project": project_name,
                "Component": "performance-analytics",
            },
        )

    @classmethod
    def get_all_schemas(
        cls, environment: str = "dev", project_name: str = "llm-investing-coach"
    ) -> list[TableSchema]:
        """Get all table schemas for the performance analytics feature."""
        return [
            cls.get_portfolios_schema(environment, project_name),
            cls.get_portfolio_snapshots_schema(environment, project_name),
            cls.get_position_snapshots_schema(environment, project_name),
            cls.get_synthetic_portfolios_schema(environment, project_name),
            cls.get_synthetic_portfolio_snapshots_schema(environment, project_name),
            cls.get_market_data_schema(environment, project_name),
            cls.get_behavioral_attribution_schema(environment, project_name),
        ]


def create_table_definition(schema: TableSchema) -> dict[str, Any]:
    """Convert TableSchema to boto3 create_table parameters."""
    table_def = {
        "TableName": schema.table_name,
        "AttributeDefinitions": [
            {"AttributeName": attr.attribute_name, "AttributeType": attr.attribute_type}
            for attr in schema.attribute_definitions
        ],
        "KeySchema": [
            {"AttributeName": key.attribute_name, "KeyType": key.key_type}
            for key in schema.key_schema
        ],
        "BillingMode": schema.billing_mode.value,
    }

    # Add Global Secondary Indexes if present
    if schema.global_secondary_indexes:
        table_def["GlobalSecondaryIndexes"] = []
        for gsi in schema.global_secondary_indexes:
            gsi_def = {
                "IndexName": gsi.index_name,
                "KeySchema": [
                    {"AttributeName": key.attribute_name, "KeyType": key.key_type}
                    for key in gsi.key_schema
                ],
                "Projection": {"ProjectionType": gsi.projection_type.value},
            }

            if gsi.non_key_attributes:
                gsi_def["Projection"]["NonKeyAttributes"] = gsi.non_key_attributes

            table_def["GlobalSecondaryIndexes"].append(gsi_def)

    # Add Stream Specification if present
    if schema.stream_specification:
        table_def["StreamSpecification"] = {
            "StreamEnabled": True,
            "StreamViewType": schema.stream_specification.value,
        }

    # Note: Point-in-Time Recovery is enabled separately after table creation

    # Add Tags if present
    if schema.tags:
        table_def["Tags"] = [
            {"Key": key, "Value": value} for key, value in schema.tags.items()
        ]

    return table_def
