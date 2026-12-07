"""Run the two-tenant acceptance scenario in a freshly created example catalog."""

from concurrent.futures import ThreadPoolExecutor
from statistics import median
from time import perf_counter

import django


def main():
    django.setup()
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.db import connections
    from django.test import Client

    from django_tenant_alias.context import tenant_context
    from django_tenant_alias.lifecycle import runtime_alias
    from django_tenant_alias.models import Tenant
    from example_project.accounts.models import Membership
    from example_project.orders.models import Order

    start = perf_counter()
    call_command("migrate_tenants", verbosity=0)
    print(f"Initial catalog migration: {perf_counter() - start:.3f} s")
    tenants = ("acme", "beta")
    clients = []
    for name in tenants:
        start = perf_counter()
        call_command("create_tenant", name)
        print(f"Provision {name}: {perf_counter() - start:.3f} s")
        user = get_user_model().objects.create_user(name)
        Membership.objects.create(user=user, tenant=Tenant.objects.get(name=name))
        with tenant_context(name):
            Order.objects.create(pk=42, description=name)
        client = Client()
        client.force_login(user)
        clients.append(client)

    def read(index):
        try:
            response = clients[index].get("/orders/42/", HTTP_X_TENANT=tenants[index])
            if (
                response.status_code != 200
                or response.json()["description"] != tenants[index]
            ):
                raise RuntimeError(f"Unexpected response for {tenants[index]}")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(read, range(2)))

    if clients[0].get("/orders/42/", HTTP_X_TENANT="beta").status_code != 403:
        raise RuntimeError("Expected membership denial")

    samples = []
    for _ in range(50):
        start = perf_counter()
        runtime_alias("acme")
        samples.append((perf_counter() - start) * 1000)
    print(f"Median warm tenant resolution (50 samples): {median(samples):.3f} ms")
    if connections["default"].settings_dict["ENGINE"] == "mysql.connector.django":
        with connections["default"].cursor() as cursor:
            cursor.execute("SHOW GLOBAL STATUS LIKE 'Max_used_connections'")
            print(
                "MySQL server connection high-water mark since startup: "
                f"{cursor.fetchone()[1]}"
            )
    call_command("migrate_tenants", check=True, verbosity=0)
    call_command("disable_tenant", "beta")
    if clients[1].get("/orders/42/", HTTP_X_TENANT="beta").status_code != 404:
        raise RuntimeError("Expected the disabled tenant to be unavailable")
    print("Both tenants passed isolation, authorization and migration checks.")


if __name__ == "__main__":
    main()
