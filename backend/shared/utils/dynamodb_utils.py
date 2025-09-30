"""
DynamoDB serialization and deserialization utilities for Lambda functions.

Provides utilities for converting between Pydantic models and DynamoDB items.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer


class DynamoDBSerializer:
    """
    Utility class for serializing Python objects to DynamoDB format.
    """

    def __init__(self) -> None:
        """Initialize the serializer."""
        self.serializer = TypeSerializer()

    def serialize_item(self, item: dict[str, Any]) -> dict[str, Any]:
        """
        Serialize a Python dictionary to DynamoDB item format.

        Args:
            item: Python dictionary to serialize

        Returns:
            DynamoDB item format
        """
        return {k: self.serializer.serialize(v) for k, v in item.items()}

    def serialize_value(self, value: Any) -> dict[str, Any]:
        """
        Serialize a single value to DynamoDB format.

        Args:
            value: Value to serialize

        Returns:
            DynamoDB value format
        """
        return self.serializer.serialize(value)

    def convert_floats_to_decimal(self, obj: Any) -> Any:
        """
        Convert floats to Decimal for DynamoDB compatibility.

        Args:
            obj: Object to convert

        Returns:
            Object with floats converted to Decimal
        """
        if isinstance(obj, float):
            return Decimal(str(obj))
        if isinstance(obj, dict):
            return {k: self.convert_floats_to_decimal(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.convert_floats_to_decimal(item) for item in obj]
        return obj

    def prepare_item_for_dynamodb(self, item: dict[str, Any]) -> dict[str, Any]:
        """
        Prepare item for DynamoDB by converting types and handling special cases.

        Args:
            item: Item to prepare

        Returns:
            DynamoDB-ready item
        """
        # Convert floats to Decimal
        converted_item = self.convert_floats_to_decimal(item)

        # Handle datetime objects
        for key, value in converted_item.items():
            if isinstance(value, datetime):
                converted_item[key] = value.isoformat()
            elif value is None:
                # Remove None values as DynamoDB doesn't support them
                del converted_item[key]

        return converted_item


class DynamoDBDeserializer:
    """
    Utility class for deserializing DynamoDB items to Python objects.
    """

    def __init__(self) -> None:
        """Initialize the deserializer."""
        self.deserializer = TypeDeserializer()

    def deserialize_item(self, item: dict[str, Any]) -> dict[str, Any]:
        """
        Deserialize a DynamoDB item to Python dictionary.

        Args:
            item: DynamoDB item to deserialize

        Returns:
            Python dictionary
        """
        return {k: self.deserializer.deserialize(v) for k, v in item.items()}

    def deserialize_value(self, value: dict[str, Any]) -> Any:
        """
        Deserialize a single DynamoDB value to Python object.

        Args:
            value: DynamoDB value to deserialize

        Returns:
            Python object
        """
        return self.deserializer.deserialize(value)

    def convert_decimals_to_float(self, obj: Any) -> Any:
        """
        Convert Decimal objects to float for JSON serialization.

        Args:
            obj: Object to convert

        Returns:
            Object with Decimals converted to float
        """
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, dict):
            return {k: self.convert_decimals_to_float(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.convert_decimals_to_float(item) for item in obj]
        return obj

    def prepare_item_from_dynamodb(self, item: dict[str, Any]) -> dict[str, Any]:
        """
        Prepare item from DynamoDB by converting types.

        Args:
            item: DynamoDB item

        Returns:
            Python-ready item
        """
        # Convert Decimals to float
        return self.convert_decimals_to_float(item)


class DynamoDBBatchOperations:
    """
    Utility class for DynamoDB batch operations.
    """

    def __init__(self, table_name: str) -> None:
        """
        Initialize batch operations.

        Args:
            table_name: DynamoDB table name
        """
        self.dynamodb = boto3.resource("dynamodb")
        self.table = self.dynamodb.Table(table_name)
        self.serializer = DynamoDBSerializer()
        self.deserializer = DynamoDBDeserializer()

    def batch_write_items(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Write multiple items to DynamoDB in batches.

        Args:
            items: List of items to write

        Returns:
            Result summary
        """
        batch_size = 25  # DynamoDB batch write limit
        total_items = len(items)
        written_items = 0
        failed_items = []

        for i in range(0, total_items, batch_size):
            batch = items[i : i + batch_size]

            try:
                with self.table.batch_writer() as batch_writer:
                    for item in batch:
                        prepared_item = self.serializer.prepare_item_for_dynamodb(item)
                        batch_writer.put_item(Item=prepared_item)

                written_items += len(batch)

            except Exception:
                failed_items.extend(batch)

        return {
            "total_items": total_items,
            "written_items": written_items,
            "failed_items": len(failed_items),
            "success_rate": written_items / total_items if total_items > 0 else 0,
        }

    def batch_get_items(self, keys: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Get multiple items from DynamoDB in batches.

        Args:
            keys: List of key dictionaries

        Returns:
            List of retrieved items
        """
        batch_size = 100  # DynamoDB batch get limit
        all_items = []

        for i in range(0, len(keys), batch_size):
            batch_keys = keys[i : i + batch_size]

            try:
                response = self.dynamodb.batch_get_item(
                    RequestItems={self.table.name: {"Keys": batch_keys}}
                )

                items = response.get("Responses", {}).get(self.table.name, [])
                for item in items:
                    prepared_item = self.deserializer.prepare_item_from_dynamodb(item)
                    all_items.append(prepared_item)

            except Exception:
                pass

        return all_items

    def query_with_pagination(
        self, key_condition: str, expression_values: dict[str, Any], limit: int = 1000
    ) -> list[dict[str, Any]]:
        """
        Query DynamoDB with automatic pagination.

        Args:
            key_condition: Key condition expression
            expression_values: Expression attribute values
            limit: Maximum number of items to return

        Returns:
            List of items
        """
        items = []
        last_evaluated_key = None

        while len(items) < limit:
            query_params = {
                "KeyConditionExpression": key_condition,
                "ExpressionAttributeValues": expression_values,
                "Limit": min(1000, limit - len(items)),  # DynamoDB query limit
            }

            if last_evaluated_key:
                query_params["ExclusiveStartKey"] = last_evaluated_key

            try:
                response = self.table.query(**query_params)

                for item in response.get("Items", []):
                    prepared_item = self.deserializer.prepare_item_from_dynamodb(item)
                    items.append(prepared_item)

                last_evaluated_key = response.get("LastEvaluatedKey")
                if not last_evaluated_key:
                    break

            except Exception:
                break

        return items[:limit]


def create_dynamodb_key(
    partition_key: str, sort_key: str | None = None
) -> dict[str, Any]:
    """
    Create a DynamoDB key dictionary.

    Args:
        partition_key: Partition key value
        sort_key: Optional sort key value

    Returns:
        DynamoDB key dictionary
    """
    key = {"pk": partition_key}
    if sort_key:
        key["sk"] = sort_key
    return key


def format_gsi_key(
    index_name: str, gsi_pk: str, gsi_sk: str | None = None
) -> dict[str, Any]:
    """
    Format a Global Secondary Index key.

    Args:
        index_name: GSI name
        gsi_pk: GSI partition key value
        gsi_sk: Optional GSI sort key value

    Returns:
        GSI key dictionary
    """
    key = {f"{index_name}_pk": gsi_pk}
    if gsi_sk:
        key[f"{index_name}_sk"] = gsi_sk
    return key


def paginated_query(
    table, query_kwargs: dict[str, Any], limit: int = 0
) -> list[dict[str, Any]]:
    """
    Execute a DynamoDB query with automatic pagination to retrieve all results.

    This utility handles DynamoDB's 1MB result size limit by automatically
    paginating through all results using LastEvaluatedKey.

    Args:
        table: DynamoDB table resource
        query_kwargs: Query parameters (KeyConditionExpression, ProjectionExpression, etc.)
        limit: Maximum number of items to return (0 = no limit)

    Returns:
        List of all items from the query

    Example:
        from shared.utils.dynamodb_utils import paginated_query

        # Get all snapshots for a portfolio (no limit)
        items = paginated_query(table, {
            'KeyConditionExpression': Key('portfolio_id').eq('demo_1'),
            'ScanIndexForward': False
        })

        # Get specific fields only (optimized network transfer)
        items = paginated_query(table, {
            'KeyConditionExpression': Key('portfolio_id').eq('demo_1'),
            'ProjectionExpression': 'synthetic_portfolio_id, trading_date, daily_return, cumulative_return',
            'ScanIndexForward': False
        })

        # Get up to 50 snapshots
        items = paginated_query(table, {
            'KeyConditionExpression': Key('portfolio_id').eq('demo_1'),
            'ScanIndexForward': False
        }, limit=50)
    """
    all_items = []

    if limit > 0:
        # With limit - single query with the specified limit
        query_kwargs["Limit"] = limit
        response = table.query(**query_kwargs)
        return response.get("Items", [])

    # No limit - paginate through all results
    last_evaluated_key = None

    while True:
        if last_evaluated_key:
            query_kwargs["ExclusiveStartKey"] = last_evaluated_key

        response = table.query(**query_kwargs)
        items = response.get("Items", [])
        all_items.extend(items)

        last_evaluated_key = response.get("LastEvaluatedKey")
        if not last_evaluated_key:
            break  # No more pages

    return all_items


def paginated_scan(
    table, scan_kwargs: dict[str, Any], limit: int = 0
) -> list[dict[str, Any]]:
    """
    Execute a DynamoDB scan with automatic pagination to retrieve all results.

    This utility handles DynamoDB's 1MB result size limit by automatically
    paginating through all results using LastEvaluatedKey.

    Args:
        table: DynamoDB table resource
        scan_kwargs: Scan parameters (FilterExpression, etc.)
        limit: Maximum number of items to return (0 = no limit)

    Returns:
        List of all items from the scan

    Example:
        from shared.utils.dynamodb_utils import paginated_scan

        # Get all items matching a filter (no limit)
        items = paginated_scan(table, {
            'FilterExpression': Attr('user_id').eq('demo_1')
        })

        # Get up to 100 items
        items = paginated_scan(table, {
            'FilterExpression': Attr('user_id').eq('demo_1')
        }, limit=100)
    """
    all_items = []

    if limit > 0:
        # With limit - single scan with the specified limit
        scan_kwargs["Limit"] = limit
        response = table.scan(**scan_kwargs)
        return response.get("Items", [])

    # No limit - paginate through all results
    last_evaluated_key = None

    while True:
        if last_evaluated_key:
            scan_kwargs["ExclusiveStartKey"] = last_evaluated_key

        response = table.scan(**scan_kwargs)
        items = response.get("Items", [])
        all_items.extend(items)

        last_evaluated_key = response.get("LastEvaluatedKey")
        if not last_evaluated_key:
            break  # No more pages

    return all_items
