import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connections

from tests.backend_helpers import backend


def storage_name(identity):
    return f"dta_{identity.hex}"


def expected_destination(storage):
    kind = backend()
    if kind == "postgresql":
        return settings.DATABASES["default"]["NAME"]
    if kind == "sqlite":
        from pathlib import Path

        path = Path(settings.DATABASES["default"]["NAME"]).parent / f"{storage}.sqlite3"
        return f"{path.resolve().as_uri()}?mode=rw"
    return storage


def test_registry_preserves_snapshots_and_rejects_rebinding():
    from django_tenant_alias.registry import register_database

    identity = uuid4()
    before = connections.settings
    first = storage_name(identity)
    alias = register_database(identity, first)
    assert alias == "dta_" + identity.hex
    assert alias not in before
    assert connections.settings[alias]["ATOMIC_REQUESTS"] is False
    assert register_database(identity, first) == alias
    with pytest.raises(ImproperlyConfigured):
        register_database(identity, storage_name(uuid4()))


def test_concurrent_registration_keeps_each_destination():
    from django_tenant_alias.registry import register_database

    def register(_):
        identity = uuid4()
        snapshot = iter(connections.settings)
        storage = storage_name(identity)
        alias = register_database(identity, storage)
        list(snapshot)
        return connections[alias].settings_dict["NAME"] == expected_destination(storage)

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(pool.map(register, range(64)))


def test_two_databases_and_migration_in_fresh_interpreter():
    import os
    from pathlib import Path

    from django.conf import settings

    from django_tenant_alias.registry import register_database
    from tests.backend_helpers import backend

    for _ in range(2):
        identity = uuid4()
        name = "dta_" + identity.hex
        kind = backend()
        if kind in {"mysql", "mariadb"}:
            with connections["default"].cursor() as cursor:
                cursor.execute(
                    f"CREATE DATABASE {connections['default'].ops.quote_name(name)}"
                )
        elif kind == "postgresql":
            with connections["default"].cursor() as cursor:
                cursor.execute(
                    f"CREATE SCHEMA {connections['default'].ops.quote_name(name)}"
                )
        else:
            (
                Path(settings.DATABASES["default"]["NAME"]).parent / f"{name}.sqlite3"
            ).touch()
        register_database(identity, name)
        child = subprocess.run(
            [
                sys.executable,
                "-c",
                """
import django, sys
from uuid import UUID
django.setup()
from django.core.management import execute_from_command_line
from django_tenant_alias.registry import register_database
alias = register_database(UUID(sys.argv[1]), sys.argv[2])
execute_from_command_line(['django', 'migrate', 'orders', '--database', alias, '--verbosity', '0'])
from django.db import connections
from example_project.orders.models import Order
assert Order.objects.using(alias).count() == 0
print(connections[alias].settings_dict['NAME'])
""",
                str(identity),
                name,
            ],
            env={
                **os.environ,
                "PYTHONPATH": os.pathsep.join(
                    [str(Path.cwd()), os.environ.get("PYTHONPATH", "")]
                ),
            },
            check=True,
            capture_output=True,
            text=True,
        )
        expected_name = connections["dta_" + identity.hex].settings_dict["NAME"]
        assert child.stdout.strip() == expected_name
        alias = "dta_" + identity.hex
        assert "orders_order" in connections[alias].introspection.table_names()


@pytest.mark.parametrize(
    "option", ["database", "db", "pool_name", "option_files", "failover"]
)
def test_driver_options_cannot_override_tenant_destination(monkeypatch, option):
    from django_tenant_alias.registry import register_database

    monkeypatch.setitem(
        connections.settings["default"].setdefault("OPTIONS", {}), option, "shared"
    )
    with pytest.raises(ImproperlyConfigured, match=option):
        identity = uuid4()
        register_database(identity, storage_name(identity))
