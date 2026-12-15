"""Enterprise data-source connector registry and adapters."""

from dm_platform.services.connectors.api import ApiConnector, ApiRequestSpec
from dm_platform.services.connectors.base import (
    ConnectorAdapter,
    ConnectorRegistry,
    DatasetReference,
)
from dm_platform.services.connectors.hdfs import HdfsConnector
from dm_platform.services.connectors.mysql import MysqlConnector
from dm_platform.services.connectors.oracle import OracleConnector
from dm_platform.services.connectors.postgres import PostgresConnector


def build_default_connector_registry() -> ConnectorRegistry:
    registry = ConnectorRegistry()
    registry.register(PostgresConnector())
    registry.register(MysqlConnector())
    registry.register(OracleConnector())
    return registry


__all__ = [
    "ApiConnector",
    "ApiRequestSpec",
    "ConnectorAdapter",
    "ConnectorRegistry",
    "DatasetReference",
    "HdfsConnector",
    "MysqlConnector",
    "OracleConnector",
    "PostgresConnector",
    "build_default_connector_registry",
]
