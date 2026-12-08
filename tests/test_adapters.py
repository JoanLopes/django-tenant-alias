from contextlib import nullcontext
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
    with pytest.raises(ImproperlyConfigured, match="Unsupported tenant database vendor"):
        register_database(identity, f"dta_{identity.hex}", source=source)
    assert f"dta_{identity.hex}" not in fake_connections.settings


def test_registry_and_lifecycle_delegate_to_selected_adapter(monkeypatch):
    import django_tenant_alias.lifecycle as lifecycle
    import django_tenant_alias.registry as registry
    from django_tenant_alias.registry import register_database

    calls = []

    class SpyAdapter:
        def connection_settings(self, config, storage):
            calls.append(("connection_settings", storage))
            return {**config, "NAME": config["NAME"]}

        def storage_exists(self, connection, storage):
            calls.append(("storage_exists", storage))
            return False

        def create_storage(self, connection, storage):
            calls.append(("create_storage", storage))

        def migration_lock(self, connection, catalog_name):
            calls.append(("migration_lock", catalog_name))
            return nullcontext()

    spy = SpyAdapter()
    monkeypatch.setattr(registry, "get_adapter", lambda connection: spy)
    monkeypatch.setattr(lifecycle, "get_adapter", lambda connection: spy)
    identity = uuid4()
    alias = register_database(identity, f"dta_{identity.hex}")
    assert alias == f"dta_{identity.hex}"
    assert calls[0][0] == "connection_settings"

