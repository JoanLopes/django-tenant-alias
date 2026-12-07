import os
import uuid

from django.db import connections


def test_runtime_account_can_use_tenant_without_provisioning_grants(manage):
    from django_tenant_alias.models import Tenant

    name = "t" + uuid.uuid4().hex
    manage("migrate_tenants")
    manage("create_tenant", name)
    tenant = Tenant.objects.get(name=name)
    account = "web_" + uuid.uuid4().hex[:20]
    password = uuid.uuid4().hex
    with connections["default"].cursor() as cursor:
        cursor.execute("CREATE USER %s@'%' IDENTIFIED BY %s", [account, password])
        shared = connections["default"].ops.quote_name(os.environ["DTA_DATABASE"])
        cursor.execute(
            f"GRANT SELECT ON {shared}.django_tenant_alias_tenant TO %s@'%'", [account]
        )
        cursor.execute(
            f"GRANT SELECT, INSERT ON `{tenant.storage_name}`.orders_order TO %s@'%'",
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
            cursor.execute("DROP USER %s@'%'", [account])
