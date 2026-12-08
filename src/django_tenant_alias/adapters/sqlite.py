import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlparse

from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import CommandError

from .base import StorageAdapter, lock_name, validate_storage_name


class SQLiteAdapter(StorageAdapter):
    def validate_storage_location(self, source, destination):
        if (
            self._path(source.settings_dict, "dta_probe").parent
            != self._path(destination.settings_dict, "dta_probe").parent
        ):
            raise ImproperlyConfigured(
                "SQLite administrative and runtime catalogs must use the same directory"
            )

    def _path(self, config, storage):
        catalog = os.fspath(config["NAME"])
        if catalog.startswith("file:"):
            catalog = unquote(urlparse(catalog).path)
        if catalog == ":memory:" or not Path(catalog).is_absolute():
            raise ImproperlyConfigured(
                "SQLite tenant catalogs must use an absolute file path"
            )
        return Path(catalog).resolve().parent / f"{storage}.sqlite3"

    def connection_settings(self, config, storage):
        validate_storage_name(storage, "SQLite")
        config["NAME"] = f"{self._path(config, storage).as_uri()}?mode=rw"
        config["OPTIONS"] = dict(config.get("OPTIONS", {}), uri=True)
        return config

    def storage_exists(self, connection, storage):
        return self._path(connection.settings_dict, storage).exists()

    def create_storage(self, connection, storage):
        path = self._path(connection.settings_dict, storage)
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
        except FileExistsError as exc:
            raise CommandError(
                f"Storage {path} was concurrently reserved; ownership is uncertain"
            ) from exc

    @contextmanager
    def migration_lock(self, connection, catalog_name):
        lock_path = (
            Path(catalog_name).resolve().parent
            / f".{lock_name(catalog_name)}.lock.sqlite3"
        )
        with sqlite3.connect(lock_path, timeout=30) as lock_db:
            lock_db.execute("PRAGMA busy_timeout = 30000")
            lock_db.execute(
                "CREATE TABLE IF NOT EXISTS tenant_management_lock (id INTEGER PRIMARY KEY)"
            )
            lock_db.execute("BEGIN EXCLUSIVE")
            try:
                yield
            finally:
                lock_db.rollback()
