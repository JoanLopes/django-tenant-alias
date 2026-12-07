from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.test import override_settings


@pytest.fixture
def catalog(manage):
    manage("migrate", "--noinput")


def test_provision_and_disable_across_processes(catalog, manage):
    from django_tenant_alias.lifecycle import runtime_alias
    from django_tenant_alias.models import Tenant

    name = "t" + uuid4().hex
    manage("create_tenant", name)
    tenant = Tenant.objects.get(name=name)
    alias = runtime_alias(name)
    assert tenant.status == Tenant.Status.READY
    tables = connections[alias].introspection.table_names()
    assert "orders_order" in tables
    assert Tenant._meta.db_table not in tables
    assert "orders_order" not in connections["default"].introspection.table_names()
    manage("disable_tenant", name)
    with pytest.raises(Tenant.DoesNotExist):
        runtime_alias(name)


def test_resume_after_seed_failure(catalog):
    from django_tenant_alias.models import Tenant

    name = "t" + uuid4().hex
    with override_settings(TENANT_ALIAS_INITIALIZE=fail_once):
        with pytest.raises(RuntimeError, match="seed failure"):
            call_command("create_tenant", name)
    tenant = Tenant.objects.get(name=name)
    assert tenant.status == Tenant.Status.FAILED
    assert tenant.storage_created
    call_command("create_tenant", name, resume=True)
    tenant.refresh_from_db()
    assert tenant.status == Tenant.Status.READY


def fail_once(tenant, alias):
    raise RuntimeError("seed failure")


def test_uncertain_storage_is_preserved(catalog):
    from django_tenant_alias.models import Tenant

    tenant = Tenant.objects.create(name="t" + uuid4().hex)
    with connections["default"].cursor() as cursor:
        cursor.execute(f"CREATE DATABASE `{tenant.storage_name}`")
    with pytest.raises(CommandError, match="ownership"):
        call_command("create_tenant", tenant.name, resume=True)
    tenant.refresh_from_db()
    assert tenant.status == Tenant.Status.FAILED
    assert not tenant.storage_created


def test_concurrent_creates_are_serialized(catalog, manage):
    name = "t" + uuid4().hex
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda _: manage("create_tenant", name, check=False), range(2))
        )
    assert sorted(result.returncode for result in results) == [0, 1]
    assert "already exists" in next(
        result.stderr for result in results if result.returncode
    )
