"""
Deployment script for AWS Lambda layer with shared domain package.

This script deploys the built Lambda layer to AWS and manages layer versions.
"""

import contextlib
import os
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError
from build_layer import LambdaLayerBuilder


class LambdaLayerDeployer:
    """Deployer for AWS Lambda layer."""

    def __init__(self, region: str | None = None, profile: str | None = None) -> None:
        """
        Initialize the layer deployer.

        Args:
            region: AWS region (defaults to environment or us-east-1)
            profile: AWS profile name (optional)
        """
        self.region = region or os.environ.get("AWS_DEFAULT_REGION", "us-east-1")

        # Create boto3 session
        session_kwargs = {"region_name": self.region}
        if profile:
            session_kwargs["profile_name"] = profile

        self.session = boto3.Session(**session_kwargs)
        self.lambda_client = self.session.client("lambda")

    def check_layer_exists(self, layer_name: str) -> dict | None:
        """
        Check if layer already exists.

        Args:
            layer_name: Name of the layer

        Returns:
            Layer information if exists, None otherwise
        """
        try:
            response = self.lambda_client.list_layer_versions(LayerName=layer_name)
            versions = response.get("LayerVersions", [])

            if versions:
                latest_version = versions[
                    0
                ]  # Versions are returned in descending order
                return {
                    "layer_name": layer_name,
                    "version": latest_version["Version"],
                    "layer_arn": latest_version["LayerVersionArn"],
                    "created_date": latest_version["CreatedDate"],
                }

            return None

        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceNotFoundException":
                return None
            raise

    def publish_layer_version(
        self,
        layer_name: str,
        zip_path: Path,
        description: str | None = None,
        compatible_runtimes: list | None = None,
    ) -> dict:
        """
        Publish a new layer version.

        Args:
            layer_name: Name of the layer
            zip_path: Path to layer zip file
            description: Layer description
            compatible_runtimes: List of compatible runtimes

        Returns:
            Layer version information
        """

        # Read zip file
        with open(zip_path, "rb") as f:
            zip_content = f.read()

        # Prepare parameters
        params = {
            "LayerName": layer_name,
            "Content": {"ZipFile": zip_content},
        }

        if description:
            params["Description"] = description

        if compatible_runtimes:
            params["CompatibleRuntimes"] = compatible_runtimes

        # Publish layer
        try:
            response = self.lambda_client.publish_layer_version(**params)

            return {
                "layer_name": layer_name,
                "version": response["Version"],
                "layer_arn": response["LayerVersionArn"],
                "created_date": response["CreatedDate"],
                "size": response["Content"]["CodeSize"],
            }

        except ClientError:
            raise

    def set_layer_permissions(
        self, layer_name: str, version: int, account_id: str | None = None
    ) -> None:
        """
        Set layer permissions for cross-account access.

        Args:
            layer_name: Name of the layer
            version: Layer version
            account_id: AWS account ID (optional, for cross-account access)
        """
        if not account_id:
            # Get current account ID
            sts_client = self.session.client("sts")
            account_id = sts_client.get_caller_identity()["Account"]

        try:
            self.lambda_client.add_layer_version_permission(
                LayerName=layer_name,
                VersionNumber=version,
                StatementId=f"allow-account-{account_id}",
                Action="lambda:GetLayerVersion",
                Principal=account_id,
            )

        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceConflictException":
                pass
            else:
                raise

    def delete_old_layer_versions(
        self,
        layer_name: str,
        keep_versions: int = 3,
        stable_versions: list | None = None,
    ) -> None:
        """
        Delete old layer versions, keeping only the specified number and protecting stable versions.

        Args:
            layer_name: Name of the layer
            keep_versions: Number of versions to keep
            stable_versions: List of stable version numbers to never delete
        """
        if stable_versions is None:
            stable_versions = [48]  # Version 48 is marked as stable

        try:
            response = self.lambda_client.list_layer_versions(LayerName=layer_name)
            versions = response.get("LayerVersions", [])

            if len(versions) <= keep_versions:
                return

            # Delete old versions, but protect stable versions
            versions_to_delete = versions[keep_versions:]

            for version_info in versions_to_delete:
                version = version_info["Version"]

                # Skip stable versions
                if version in stable_versions:
                    continue

                with contextlib.suppress(ClientError):
                    self.lambda_client.delete_layer_version(
                        LayerName=layer_name, VersionNumber=version
                    )

        except ClientError:
            pass

    def get_layer_usage(self, layer_arn: str) -> list:
        """
        Get Lambda functions using this layer.

        Args:
            layer_arn: Layer ARN

        Returns:
            List of function names using the layer
        """
        functions_using_layer = []

        try:
            paginator = self.lambda_client.get_paginator("list_functions")

            for page in paginator.paginate():
                for function in page["Functions"]:
                    layers = function.get("Layers", [])
                    for layer in layers:
                        if layer["Arn"].startswith(layer_arn.rsplit(":", 1)[0]):
                            functions_using_layer.append(function["FunctionName"])
                            break

        except ClientError:
            pass

        return functions_using_layer

    def deploy_layer(
        self,
        zip_path: Path,
        layer_info: dict,
        keep_old_versions: int = 3,
        set_permissions: bool = True,
    ) -> dict:
        """
        Deploy the Lambda layer.

        Args:
            zip_path: Path to layer zip file
            layer_info: Layer information dictionary
            keep_old_versions: Number of old versions to keep
            set_permissions: Whether to set layer permissions

        Returns:
            Deployment result
        """
        layer_name = layer_info["layer_name"]

        # Check if layer exists
        existing_layer = self.check_layer_exists(layer_name)
        if existing_layer:
            pass
        else:
            pass

        # Publish new version
        new_version = self.publish_layer_version(
            layer_name=layer_name,
            zip_path=zip_path,
            description=layer_info.get("description"),
            compatible_runtimes=layer_info.get("compatible_runtimes"),
        )

        # Set permissions
        if set_permissions:
            self.set_layer_permissions(layer_name, new_version["version"])

        # Clean up old versions (protecting stable versions)
        if keep_old_versions > 0:
            self.delete_old_layer_versions(
                layer_name, keep_old_versions, stable_versions=[48]
            )

        # Get layer usage
        functions_using_layer = self.get_layer_usage(new_version["layer_arn"])

        return {
            "layer_info": new_version,
            "functions_using_layer": functions_using_layer,
            "deployment_region": self.region,
        }

    def update_function_layers(self, function_names: list, layer_arn: str) -> None:
        """
        Update Lambda functions to use the new layer version.

        Args:
            function_names: List of function names to update
            layer_arn: New layer ARN
        """

        for function_name in function_names:
            try:
                # Get current function configuration
                response = self.lambda_client.get_function_configuration(
                    FunctionName=function_name
                )

                current_layers = response.get("Layers", [])

                # Update layer ARN (replace old version with new)
                updated_layers = []
                layer_base_arn = layer_arn.rsplit(":", 1)[0]
                layer_updated = False

                for layer in current_layers:
                    if layer["Arn"].startswith(layer_base_arn):
                        updated_layers.append(layer_arn)
                        layer_updated = True
                    else:
                        updated_layers.append(layer["Arn"])

                # If layer wasn't found, add it
                if not layer_updated:
                    updated_layers.append(layer_arn)

                # Update function configuration
                self.lambda_client.update_function_configuration(
                    FunctionName=function_name, Layers=updated_layers
                )

            except ClientError:
                pass


def main() -> None:
    """Main function for deploying Lambda layer."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Deploy AWS Lambda layer for shared domain package"
    )
    parser.add_argument("--region", help="AWS region (default: us-east-1)")
    parser.add_argument("--profile", help="AWS profile name")
    parser.add_argument(
        "--build", action="store_true", help="Build layer before deploying"
    )
    parser.add_argument("--zip-path", help="Path to existing layer zip file")
    parser.add_argument(
        "--keep-versions", type=int, default=3, help="Number of old versions to keep"
    )
    parser.add_argument(
        "--update-functions", nargs="*", help="Function names to update with new layer"
    )

    args = parser.parse_args()

    # Build layer if requested
    if args.build:
        builder = LambdaLayerBuilder()
        zip_path = builder.build_layer()
        layer_info = builder.get_layer_info()
    elif args.zip_path:
        zip_path = Path(args.zip_path)
        if not zip_path.exists():
            sys.exit(1)

        # Create default layer info
        layer_info = {
            "layer_name": "performance-analytics-shared",
            "description": "Shared domain package for Performance Analytics Lambda functions - v49 with corrected active weight calculations and removed magic defaults (v48 is stable)",
            "compatible_runtimes": ["python3.13"],
        }
    else:
        sys.exit(1)

    # Deploy layer
    try:
        deployer = LambdaLayerDeployer(args.region, args.profile)

        deployment_result = deployer.deploy_layer(
            zip_path=zip_path,
            layer_info=layer_info,
            keep_old_versions=args.keep_versions,
        )

        # Update functions if requested
        if args.update_functions:
            deployer.update_function_layers(
                function_names=args.update_functions,
                layer_arn=deployment_result["layer_info"]["layer_arn"],
            )

        if deployment_result["functions_using_layer"]:
            pass

    except Exception:
        sys.exit(1)


if __name__ == "__main__":
    main()
