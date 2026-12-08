from contextlib import contextmanager
from hashlib import sha256

from django.core.exceptions import ImproperlyConfigured

from .base import StorageAdapter


class PostgreSQLAdapter(StorageAdapter):
    def connection_settings(self, config, storage):
        options = config["OPTIONS"].get("options", "")
        if not isinstance(options, str):
            raise ImproperlyConfigured("PostgreSQL OPTIONS['options'] must be a string")
        if (len(options) - len(options.rstrip("\\"))) % 2:
            raise ImproperlyConfigured(
                "PostgreSQL OPTIONS['options'] cannot end in an unpaired backslash"
            )
        config["OPTIONS"]["options"] = f"{options} -c search_path={storage}"
        return config

    def storage_exists(self, connection, storage):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM information_schema.schemata WHERE schema_name = %s",
                [storage],
            )
            return cursor.fetchone() is not None

    def create_storage(self, connection, storage):
        with connection.cursor() as cursor:
            cursor.execute(f"CREATE SCHEMA {connection.ops.quote_name(storage)}")

    @contextmanager
    def migration_lock(self, connection, catalog_name):
        lock_name = sha256(
            ("django-tenant-alias:" + catalog_name).encode()
        ).hexdigest()
        lock_id = int(lock_name[:16], 16) - (1 << 63)
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(%s)", [lock_id])
            try:
                yield
            finally:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [lock_id])
