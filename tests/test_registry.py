import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.db import connections


def test_registry_preserves_snapshots_and_rejects_rebinding():
    from django_tenant_alias.registry import register_database

    identity = uuid4()
    before = connections.settings
    alias = register_database(identity, "first")
    assert alias == "dta_" + identity.hex
    assert alias not in before
    assert connections.settings[alias]["ATOMIC_REQUESTS"] is False
    assert register_database(identity, "first") == alias
    with pytest.raises(ImproperlyConfigured):
        register_database(identity, "second")


def test_concurrent_registration_keeps_each_destination():
    from django_tenant_alias.registry import register_database

    def register(_):
        identity = uuid4()
        snapshot = iter(connections.settings)
        alias = register_database(identity, identity.hex)
        list(snapshot)
        return connections[alias].settings_dict["NAME"] == identity.hex

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(pool.map(register, range(64)))


def test_two_databases_and_migration_in_fresh_interpreter():
    from django_tenant_alias.registry import register_database

    for _ in range(2):
        identity = uuid4()
        name = "dta_" + identity.hex
        with connections["default"].cursor() as cursor:
            cursor.execute(f"CREATE DATABASE `{name}`")
        alias = register_database(identity, name)
        subprocess.run(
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
""",
                str(identity),
                name,
            ],
            check=True,
        )
        with connections[alias].cursor() as cursor:
            cursor.execute("SELECT DATABASE(), COUNT(*) FROM orders_order")
            assert cursor.fetchone() == (name, 0)


@pytest.mark.parametrize(
    "option", ["database", "db", "pool_name", "option_files", "failover"]
)
def test_driver_options_cannot_override_tenant_destination(monkeypatch, option):
    from django_tenant_alias.registry import register_database

    monkeypatch.setitem(connections.settings["default"]["OPTIONS"], option, "shared")
    with pytest.raises(ImproperlyConfigured, match=option):
        register_database(uuid4(), "tenant_data")
