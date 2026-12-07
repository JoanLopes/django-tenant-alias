import os
import uuid

import pytest
from django.db import connections

from tests.backend_helpers import backend


@pytest.mark.skipif(
    backend() not in {"mysql", "mariadb"},
    reason="server-account grants are MySQL-family specific",
)
def test_runtime_account_can_use_tenant_without_provisioning_grants(manage):
    from django_tenant_alias.models import Tenant

    name = "t" + uuid.uuid4().hex
    manage("migrate_tenants")
    manage("create_tenant", name)
    tenant = Tenant.objects.get(name=name)
    account = "web_" + uuid.uuid4().hex[:20]
    password = uuid.uuid4().hex
    with connections["default"].cursor() as cursor:
        cursor.execute("CREATE USER %s@'%%' IDENTIFIED BY %s", [account, password])
        shared = connections["default"].ops.quote_name(os.environ["DTA_DATABASE"])
        cursor.execute(
            f"GRANT SELECT ON {shared}.django_tenant_alias_tenant TO %s@'%%'", [account]
        )
        cursor.execute(
            f"GRANT SELECT, INSERT ON `{tenant.storage_name}`.orders_order TO %s@'%%'",
            [account],
        )
    env = {"DTA_USER": account, "DTA_PASSWORD": password, "DTA_ADMIN_USER": ""}
    try:
        result = manage(
            "tenant_command",
            name,
            "shell",
            "-c",
            """
from example_project.orders.models import Order
Order.objects.create(description='runtime')
assert Order.objects.get().description == 'runtime'
""",
            env=env,
        )
        assert result.returncode == 0
        denied = manage("create_tenant", "another", env=env, check=False)
        assert denied.returncode and "TENANT_ALIAS_ADMIN_ALIAS" in denied.stderr
    finally:
        with connections["default"].cursor() as cursor:
            cursor.execute("DROP USER %s@'%%'", [account])


@pytest.mark.skipif(
    backend() != "postgresql", reason="PostgreSQL schema grants are backend specific"
)
def test_postgresql_runtime_role_has_only_explicit_tenant_grants(manage):
    from django.conf import settings

    from django_tenant_alias.models import Tenant

    name = "t" + uuid.uuid4().hex
    manage("migrate_tenants")
    manage("create_tenant", name)
    tenant = Tenant.objects.get(name=name)
    role = "web_" + uuid.uuid4().hex[:20]
    password = uuid.uuid4().hex
    admin = connections["default"]
    catalog_name = settings.DATABASES["default"]["NAME"]
    with admin.cursor() as cursor:
        cursor.execute(
            f"CREATE ROLE {admin.ops.quote_name(role)} LOGIN PASSWORD %s", [password]
        )
        cursor.execute(
            f"GRANT CONNECT ON DATABASE {admin.ops.quote_name(catalog_name)} TO {admin.ops.quote_name(role)}"
        )
        cursor.execute(
            f"GRANT SELECT ON django_tenant_alias_tenant TO {admin.ops.quote_name(role)}"
        )
        cursor.execute(
            f"GRANT USAGE ON SCHEMA {admin.ops.quote_name(tenant.storage_name)} TO {admin.ops.quote_name(role)}"
        )
        cursor.execute(
            f"GRANT SELECT, INSERT ON {admin.ops.quote_name(tenant.storage_name)}.orders_order TO {admin.ops.quote_name(role)}"
        )
    env = {
        "DTA_USER": role,
        "DTA_PASSWORD": password,
        "DTA_ADMIN_USER": "",
        "DTA_ADMIN_PASSWORD": "",
    }
    try:
        result = manage(
            "tenant_command",
            name,
            "shell",
            "-c",
            "from example_project.orders.models import Order; Order.objects.create(pk=42, description='runtime'); assert Order.objects.get(pk=42).description == 'runtime'",
            env=env,
        )
        assert result.returncode == 0
        denied = manage("create_tenant", "another", env=env, check=False)
        assert denied.returncode and "TENANT_ALIAS_ADMIN_ALIAS" in denied.stderr
    finally:
        with admin.cursor() as cursor:
            cursor.execute(f"DROP OWNED BY {admin.ops.quote_name(role)}")
            cursor.execute(
                f"REVOKE CONNECT ON DATABASE {admin.ops.quote_name(catalog_name)} FROM {admin.ops.quote_name(role)}"
            )
            cursor.execute(f"DROP ROLE {admin.ops.quote_name(role)}")
