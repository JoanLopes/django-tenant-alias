from uuid import uuid4

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import OperationalError, connections

from django_tenant_alias.registry import register_database


def _database_config(engine, *, name, options=None):
    return {
        "ENGINE": engine,
        "NAME": name,
        "USER": settings.DATABASES["default"].get("USER", ""),
        "PASSWORD": settings.DATABASES["default"].get("PASSWORD", ""),
        "HOST": settings.DATABASES["default"].get("HOST", ""),
        "PORT": settings.DATABASES["default"].get("PORT", ""),
        "OPTIONS": options or {},
        "ATOMIC_REQUESTS": False,
        "AUTOCOMMIT": True,
        "CONN_MAX_AGE": 0,
        "CONN_HEALTH_CHECKS": False,
        "TIME_ZONE": None,
        "TEST": {},
    }


class _PublishedSource:
    def __init__(self, alias, config):
        self.alias = alias
        self.config = config
        self.snapshot = None

    def __enter__(self):
        self.snapshot = connections.settings
        connections.settings = {**self.snapshot, self.alias: self.config}

    def __exit__(self, *_):
        if self.alias in connections:
            connections[self.alias].close()
        connections.settings = self.snapshot


def test_sqlite_pathlike_catalog_is_uri_encoded_and_connection_is_read_write(tmp_path):
    identity = uuid4()
    catalog = tmp_path / "catalog #1?.sqlite3"
    catalog.touch()
    source = "backend_sqlite_" + identity.hex
    with _PublishedSource(
        source, _database_config("django.db.backends.sqlite3", name=catalog)
    ):
        alias = register_database(identity, f"dta_{identity.hex}", source=source)
        configured = connections.settings[alias]
        assert configured["NAME"] == (
            (tmp_path / f"dta_{identity.hex}.sqlite3").as_uri() + "?mode=rw"
        )
        assert configured["OPTIONS"]["uri"] is True
        tenant_file = tmp_path / f"dta_{identity.hex}.sqlite3"
        assert not tenant_file.exists()
        with pytest.raises(OperationalError):
            with connections[alias].cursor() as cursor:
                cursor.execute("SELECT 1")
        assert not tenant_file.exists()
        tenant_file.touch()
        with connections[alias].cursor() as cursor:
            cursor.execute("CREATE TABLE probe (value INTEGER)")
            cursor.execute("INSERT INTO probe VALUES (1)")
        connections[alias].close()


def test_postgresql_alias_reuses_catalog_and_forces_isolated_search_path():
    if "postgresql" not in settings.DATABASES["default"]["ENGINE"]:
        pytest.skip("PostgreSQL backend is not selected in this test run")
    identity = uuid4()
    source = "backend_pg_" + identity.hex
    catalog = settings.DATABASES["default"]["NAME"]
    config = _database_config(
        "django.db.backends.postgresql",
        name=catalog,
        options={"options": r"-c application_name=tenant\ suite -c search_path=public"},
    )
    with _PublishedSource(source, config):
        alias = register_database(identity, f"dta_{identity.hex}", source=source)
        configured = connections.settings[alias]
        assert configured["NAME"] == catalog
        assert configured["OPTIONS"]["options"] == (
            r"-c application_name=tenant\ suite -c search_path=public"
            f" -c search_path=dta_{identity.hex}"
        )
        with connections[source].cursor() as cursor:
            cursor.execute(f'CREATE SCHEMA "dta_{identity.hex}"')
        try:
            with connections[alias].cursor() as cursor:
                cursor.execute(
                    "SELECT current_setting('application_name'), current_schema(), "
                    "current_schemas(false)"
                )
                application_name, current_schema, schemas = cursor.fetchone()
            assert application_name == "tenant suite"
            assert current_schema == f"dta_{identity.hex}"
            assert schemas == [f"dta_{identity.hex}"]
        finally:
            connections[alias].close()
            with connections[source].cursor() as cursor:
                cursor.execute(f'DROP SCHEMA "dta_{identity.hex}" CASCADE')


def test_postgresql_rejects_options_that_override_connection_destination():
    if "postgresql" not in settings.DATABASES["default"]["ENGINE"]:
        pytest.skip("PostgreSQL backend is not selected in this test run")
    identity = uuid4()
    source = "backend_pg_" + identity.hex
    config = _database_config(
        "django.db.backends.postgresql",
        name=settings.DATABASES["default"]["NAME"],
        options={"dbname": "another_catalog"},
    )
    with _PublishedSource(source, config):
        with pytest.raises(ImproperlyConfigured, match="dbname"):
            register_database(identity, f"dta_{identity.hex}", source=source)


def test_postgresql_rejects_options_ending_in_unpaired_backslash():
    if "postgresql" not in settings.DATABASES["default"]["ENGINE"]:
        pytest.skip("PostgreSQL backend is not selected in this test run")
    identity = uuid4()
    source = "backend_pg_" + identity.hex
    config = _database_config(
        "django.db.backends.postgresql",
        name=settings.DATABASES["default"]["NAME"],
        options={"options": "-c application_name=tenant\\"},
    )
    with _PublishedSource(source, config):
        with pytest.raises(ImproperlyConfigured, match="unpaired backslash"):
            register_database(identity, f"dta_{identity.hex}", source=source)


def test_mysql_registry_preserves_custom_storage_names_and_engine():
    identity = uuid4()
    source = "backend_mysql_" + identity.hex
    configured_source = settings.DATABASES["default"]
    if "mysql" not in configured_source["ENGINE"]:
        pytest.skip("MySQL backend is not selected in this test run")
    with _PublishedSource(source, configured_source):
        alias = register_database(identity, "tenant_data", source=source)
        assert connections.settings[alias]["NAME"] == "tenant_data"
        assert connections.settings[alias]["ENGINE"] == configured_source["ENGINE"]
        connections[alias].close()
