import json
from uuid import uuid4

from django.core.management import call_command
from django.db import connections

from tests.backend_helpers import dbshell_query


def test_tenant_commands_use_selected_database(manage, tmp_path):
    from django_tenant_alias.lifecycle import runtime_alias
    from django_tenant_alias.models import Tenant

    call_command("migrate", verbosity=0)
    name = "t" + uuid4().hex
    manage("create_tenant", name)
    fixture = tmp_path / "orders.json"
    fixture.write_text(
        json.dumps(
            [{"model": "orders.order", "pk": 42, "fields": {"description": name}}]
        )
    )
    manage("tenant_command", name, "loaddata", str(fixture))
    command = "from example_project.orders.models import Order; print(Order.objects.get(pk=42).description)"
    assert name in manage("tenant_command", name, "shell", "-c", command).stdout
    arguments, expected = dbshell_query(Tenant.objects.get(name=name).storage_name)
    dbshell = manage("tenant_command", name, "dbshell", "--", *arguments)
    assert expected in dbshell.stdout
    assert manage(
        "tenant_command",
        name,
        "loaddata",
        "--database=default",
        str(fixture),
        check=False,
    ).returncode
    assert connections[runtime_alias(name)].introspection.table_names()


def test_migrate_all_checks_and_reports_partial_failure(manage):
    from django_tenant_alias.lifecycle import runtime_alias
    from django_tenant_alias.models import Tenant

    manage("migrate_tenants")
    names = ["t" + uuid4().hex for _ in range(2)]
    for name in names:
        manage("create_tenant", name)
    alias = runtime_alias(names[1])
    from django.db.migrations.recorder import MigrationRecorder

    recorder = MigrationRecorder(connections[alias])
    # A skipped shared migration is still recorded on each tenant.
    recorder.record_unapplied("sessions", "0001_initial")
    result = manage("migrate_tenants", "--check", check=False)
    assert result.returncode == 1 and names[1] in result.stderr
    assert ("sessions", "0001_initial") not in recorder.applied_migrations()
    assert names[1] in manage("showmigrations_tenants").stdout
    invalid = Tenant.objects.create(
        name="a" + uuid4().hex, status=Tenant.Status.READY.value
    )
    result = manage("migrate_tenants", check=False)
    assert result.returncode == 1 and invalid.name in result.stderr
    assert ("sessions", "0001_initial") in recorder.applied_migrations()
    invalid.delete()
    manage("migrate_tenants", "--check")


def test_fleet_applies_historical_data_migration_to_each_tenant(manage, tmp_path):
    import os
    import shutil
    from pathlib import Path

    from django_tenant_alias.context import tenant_context
    from example_project.orders.models import Order

    manage("migrate_tenants")
    names = ["t" + uuid4().hex for _ in range(2)]
    for name in names:
        manage("create_tenant", name)
        with tenant_context(name):
            Order.objects.create(pk=42, description=name)
    shutil.copytree(
        Path(__file__).parents[1] / "example_project/orders/migrations",
        tmp_path / "order_migrations",
    )
    (tmp_path / "order_migrations/0004_mark_orders.py").write_text("""
from django.db import migrations
from django.db.models import Value
from django.db.models.functions import Concat

def mark(apps, schema_editor):
    orders = apps.get_model("orders", "Order").objects.using(schema_editor.connection.alias)
    orders.update(description=Concat("description", Value("-migrated")))

class Migration(migrations.Migration):
    dependencies = [("orders", "0003_tag_order_tags")]
    operations = [migrations.RunPython(mark, migrations.RunPython.noop)]
""")
    (tmp_path / "migration_settings.py").write_text(
        'from example_project.settings import *\nMIGRATION_MODULES = {"orders": "order_migrations"}\n'
    )
    env = {
        "PYTHONPATH": os.pathsep.join([str(tmp_path), str(Path.cwd())]),
        "DJANGO_SETTINGS_MODULE": "migration_settings",
    }
    manage("migrate_tenants", env=env)
    for name in names:
        with tenant_context(name):
            assert Order.objects.get(pk=42).description == name + "-migrated"
