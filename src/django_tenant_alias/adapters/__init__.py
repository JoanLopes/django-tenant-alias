from django.core.exceptions import ImproperlyConfigured

from .mysql import MySQLAdapter
from .postgresql import PostgreSQLAdapter
from .sqlite import SQLiteAdapter


def get_adapter(connection):
    try:
        return {
            "mysql": MySQLAdapter,
            "mariadb": MySQLAdapter,
            "postgresql": PostgreSQLAdapter,
            "sqlite": SQLiteAdapter,
            "sqlite3": SQLiteAdapter,
        }[connection.vendor]()
    except KeyError as exc:
        raise ImproperlyConfigured(
            f"Unsupported tenant database vendor: {connection.vendor}"
        ) from exc
