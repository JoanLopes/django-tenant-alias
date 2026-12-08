from functools import wraps
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.db import connections


def test_unknown_vendor_fails_before_alias_publication(monkeypatch):
    import django_tenant_alias.registry as registry
    from django_tenant_alias.registry import register_database

    source = "adapter-unknown"
    settings = dict(connections.settings)
    settings[source] = {
        **connections.settings["default"],
        "ENGINE": "tests.unknown",
        "NAME": "catalog",
    }

    class FakeConnections:
        def __init__(self):
            self.settings = settings

        def __getitem__(self, alias):
            return SimpleNamespace(vendor="unknown")

    fake_connections = FakeConnections()
    monkeypatch.setattr(registry, "connections", fake_connections)

    identity = uuid4()
    with pytest.raises(
        ImproperlyConfigured, match="Unsupported tenant database vendor"
    ):
        register_database(identity, f"dta_{identity.hex}", source=source)
    assert f"dta_{identity.hex}" not in fake_connections.settings


def test_registry_and_lifecycle_delegate_to_selected_adapter(monkeypatch):
    from django.core.management import call_command

    from django_tenant_alias.adapters.sqlite import SQLiteAdapter
    from django_tenant_alias.lifecycle import runtime_alias

    calls = []
    call_command("migrate", interactive=False, verbosity=0)
    for method in (
        "connection_settings",
        "storage_exists",
        "create_storage",
        "migration_lock",
    ):
        original = getattr(SQLiteAdapter, method)

        @wraps(original)
        def spy(*args, _method=method, _original=original, **kwargs):
            calls.append(_method)
            return _original(*args, **kwargs)

        monkeypatch.setattr(SQLiteAdapter, method, spy)

    name = "adapter_" + uuid4().hex[:8]
    call_command("create_tenant", name, verbosity=0)
    assert runtime_alias(name).startswith("dta_")
    assert {
        "connection_settings",
        "storage_exists",
        "create_storage",
        "migration_lock",
    } <= set(calls)


@pytest.mark.parametrize("vendor", ["postgresql", "sqlite"])
def test_schema_storage_names_are_validated_by_adapter(vendor):
    from django_tenant_alias.adapters import get_adapter

    connection = SimpleNamespace(vendor=vendor)
    adapter = get_adapter(connection)
    with pytest.raises(ImproperlyConfigured, match="Invalid"):
        adapter.connection_settings({"NAME": "/tmp/catalog", "OPTIONS": {}}, "bad-name")


def test_sqlite_admin_and_runtime_catalogs_must_share_directory(tmp_path):
    from django_tenant_alias.adapters.sqlite import SQLiteAdapter

    adapter = SQLiteAdapter()
    source = SimpleNamespace(settings_dict={"NAME": str(tmp_path / "admin.sqlite3")})
    runtime = SimpleNamespace(
        settings_dict={"NAME": str(tmp_path / "other" / "catalog.sqlite3")}
    )
    with pytest.raises(ImproperlyConfigured, match="same directory"):
        adapter.validate_storage_location(source, runtime)
