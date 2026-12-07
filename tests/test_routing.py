import asyncio
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.db import connections
from django.test import AsyncClient, Client, override_settings
from django.test.utils import CaptureQueriesContext


@pytest.fixture(scope="module")
def tenants(environment):
    from django_tenant_alias.context import tenant_context
    from example_project.orders.models import Order

    call_command("migrate", verbosity=0)
    names = ["t" + uuid4().hex for _ in range(2)]
    for name in names:
        call_command("create_tenant", name)
        with tenant_context(name):
            Order.objects.create(pk=42, description=name)
    return names


def test_orm_context_and_transactions(tenants):
    from django_tenant_alias.context import TenantAccessError, tenant_context
    from django_tenant_alias.db import tenant_atomic, tenant_on_commit
    from example_project.orders.models import Order

    with pytest.raises(TenantAccessError):
        Order.objects.count()
    callbacks = []
    with tenant_context(tenants[0]):
        first = Order.objects.get(pk=42)
        with tenant_context(tenants[1]), pytest.raises(TenantAccessError):
            first.save()
        with pytest.raises(ValueError), tenant_atomic():
            Order.objects.bulk_create([Order(description="rolled back")])
            tenant_on_commit(lambda: callbacks.append("rollback"))
            raise ValueError
        assert not Order.objects.filter(description="rolled back").exists()
        with tenant_atomic():
            tenant_on_commit(lambda: callbacks.append("commit"))
            assert callbacks == []
        assert callbacks == ["commit"]
        assert Order.objects.get(pk=42).description == tenants[0]


@override_settings(ROOT_URLCONF="tests.urls")
def test_http_isolation_and_denial(tenants):
    from django.contrib.auth import get_user_model

    from django_tenant_alias.context import TenantAccessError, current_tenant
    from django_tenant_alias.lifecycle import runtime_alias
    from django_tenant_alias.models import Tenant
    from example_project.accounts.models import Membership

    clients = []
    for name in tenants:
        user = get_user_model().objects.create_user(name)
        Membership.objects.create(user=user, tenant=Tenant.objects.get(name=name))
        client = Client()
        client.force_login(user)
        clients.append(client)

    def read(index):
        response = clients[index].get(
            "/orders/42/", headers={"X-Tenant": tenants[index]}
        )
        assert response.status_code == 200
        assert current_tenant() is None
        return response.json()["description"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(read, (0, 1))) == tenants
    with CaptureQueriesContext(connections[runtime_alias(tenants[1])]) as queries:
        assert (
            clients[0].get("/orders/42/", HTTP_X_TENANT=tenants[1]).status_code == 403
        )
        with pytest.raises(TenantAccessError):
            clients[0].get("/unguarded/", HTTP_X_TENANT=tenants[1])
    assert len(queries) == 0
    assert current_tenant() is None

    async def exercise_asgi():
        async def get(index):
            client = AsyncClient()
            client.cookies = clients[index].cookies
            response = await client.get(
                "/async-orders/42/", headers={"X-Tenant": tenants[index]}
            )
            return response.json()["description"]

        return await asyncio.gather(get(0), get(1))

    assert asyncio.run(exercise_asgi()) == tenants


def test_streaming_iterators_restore_the_consumer_context(tenants):
    from django_tenant_alias.context import (
        current_tenant,
        tenant_context,
        tenant_iterator,
    )
    from example_project.orders.models import Order

    with tenant_context(tenants[0]):
        stream = tenant_iterator(
            Order.objects.values_list("description", flat=True).iterator()
        )

    with tenant_context(tenants[1]):
        assert next(stream) == tenants[0]
        assert current_tenant() == tenants[1]
        stream.close()

    async def content():
        yield (await Order.objects.aget(pk=42)).description

    with tenant_context(tenants[1]):
        async_stream = tenant_iterator(content())

    async def consume():
        assert await anext(async_stream) == tenants[1]
        assert current_tenant() is None
        await async_stream.aclose()

    asyncio.run(consume())
