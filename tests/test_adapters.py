from copy import deepcopy
from functools import wraps
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connections

from tests.backend_helpers import backend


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

    from django_tenant_alias.adapters import get_adapter
    from django_tenant_alias.lifecycle import runtime_alias

    calls = []
    call_command("migrate", interactive=False, verbosity=0)
    adapter_class = type(get_adapter(connections["default"]))
    for method in (
        "connection_settings",
        "storage_exists",
        "create_storage",
        "migration_lock",
    ):
        original = getattr(adapter_class, method)

        @wraps(original)
        def spy(*args, _method=method, _original=original, **kwargs):
            calls.append(_method)
            return _original(*args, **kwargs)

        monkeypatch.setattr(adapter_class, method, spy)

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


@pytest.mark.skipif(
    backend() != "sqlite",
    reason="SQLite catalog wiring regression",
)
def test_sqlite_create_tenant_rejects_admin_catalog_in_other_directory(
    tmp_path, monkeypatch, manage
):
    from django.core.management import call_command

    from django_tenant_alias.models import Tenant

    manage("migrate", "--noinput")
    admin_alias = "miswired_admin"
    admin_catalog = tmp_path / "admin" / "catalog.sqlite3"
    admin_catalog.parent.mkdir()
    admin_catalog.touch()
    admin_config = deepcopy(connections.settings["default"])
    admin_config["NAME"] = str(admin_catalog)
    snapshot = connections.settings
    connections.settings = {**snapshot, admin_alias: admin_config}
    monkeypatch.setattr(
        settings, "TENANT_ALIAS_ADMIN_ALIAS", admin_alias, raising=False
    )
    name = "wrong_catalog_" + uuid4().hex[:8]
    try:
        with pytest.raises(ImproperlyConfigured, match="same directory"):
            call_command("create_tenant", name, verbosity=0)
        tenant = Tenant.objects.get(name=name)
        assert tenant.status == Tenant.Status.FAILED
        assert not (admin_catalog.parent / f"{tenant.storage_name}.sqlite3").exists()
        assert tenant.status != Tenant.Status.READY
    finally:
        connections[admin_alias].close()
        connections.settings = snapshot
