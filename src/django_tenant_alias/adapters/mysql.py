from contextlib import contextmanager
from hashlib import sha256

from django.core.management.base import CommandError

from .base import StorageAdapter


class MySQLAdapter(StorageAdapter):
    def connection_settings(self, config, storage):
        config["NAME"] = storage
        return config

    def storage_exists(self, connection, storage):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM information_schema.schemata WHERE schema_name = %s",
                [storage],
            )
            return cursor.fetchone() is not None

    def create_storage(self, connection, storage):
        quoted = connection.ops.quote_name(storage)
        with connection.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE {quoted} CHARACTER SET utf8mb4")

    @contextmanager
    def migration_lock(self, connection, catalog_name):
        lock_name = sha256(
            ("django-tenant-alias:" + catalog_name).encode()
        ).hexdigest()
        with connection.cursor() as cursor:
            cursor.execute("SELECT GET_LOCK(%s, 30)", [lock_name])
            if cursor.fetchone()[0] != 1:
                raise CommandError("Timed out waiting for the tenant management lock")
            try:
                yield
            finally:
                cursor.execute("SELECT RELEASE_LOCK(%s)", [lock_name])
                cursor.fetchone()
