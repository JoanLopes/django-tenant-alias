import json
from uuid import uuid4

from django.core.management import call_command
from django.db import connections


def test_tenant_commands_use_selected_database(manage, tmp_path):
    from django_tenant_alias.models import Tenant
    from django_tenant_alias.lifecycle import runtime_alias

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
    dbshell = manage(
        "tenant_command", name, "dbshell", "--", "-Nse", "SELECT DATABASE()"
    )
    assert Tenant.objects.get(name=name).storage_name in dbshell.stdout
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
