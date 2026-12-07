import asyncio
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.db import connections
from django.test import override_settings


def test_runtime_rejects_noncanonical_names_and_reserved_aliases(monkeypatch):
    from django.conf import settings

    from django_tenant_alias.checks import tenant_configuration
    from django_tenant_alias.lifecycle import runtime_alias
    from django_tenant_alias.models import Tenant

    call_command("migrate", verbosity=0)
    name = "t" + uuid4().hex
    call_command("create_tenant", name)
    with pytest.raises(Tenant.DoesNotExist):
        runtime_alias(name.upper())
    identity = uuid4()
    alias = "dta_" + identity.hex
    monkeypatch.setitem(settings.DATABASES, alias, connections.settings["default"])
    assert "tenant_alias.E002" in {error.id for error in tenant_configuration(None)}


def test_detached_task_expires_with_parent():
    from django_tenant_alias.context import TenantAccessError, _scope, require_alias

    async def exercise():
        async def child():
            return require_alias()

        with _scope("a", "dta_a", authorized=True):
            task = asyncio.create_task(child())
        with pytest.raises(TenantAccessError):
            await task

    asyncio.run(exercise())


def test_m2m_and_drf_permission():
    from django.contrib.auth import get_user_model
    from rest_framework.response import Response
    from rest_framework.test import APIRequestFactory, force_authenticate
    from rest_framework.views import APIView

    from django_tenant_alias.context import _scope, tenant_context
    from django_tenant_alias.lifecycle import runtime_alias
    from django_tenant_alias.permissions import TenantAccessPermission
    from example_project.orders.models import Order, Tag

    call_command("migrate", verbosity=0)
    names = ["t" + uuid4().hex for _ in range(2)]
    for name in names:
        call_command("create_tenant", name)
        with tenant_context(name):
            order = Order.objects.create(pk=42, description=name)
            tag = Tag.objects.create(label=name)
            order.tags.add(tag)
            assert order.tags.get().label == name
    with tenant_context(names[0]):
        assert Tag.objects.count() == 1

    class ListOrders(APIView):
        permission_classes = [TenantAccessPermission]

        def get(self, request):
            return Response(list(Order.objects.values_list("description", flat=True)))

    request = APIRequestFactory().get("/")
    force_authenticate(request, user=get_user_model()(username="editor"))
    with _scope(names[0], runtime_alias(names[0]), authorized=False):
        with override_settings(TENANT_ALIAS_ACCESS_CHECK=lambda user, name: False):
            assert ListOrders.as_view()(request).status_code == 403
        with override_settings(TENANT_ALIAS_ACCESS_CHECK=lambda user, name: True):
            assert ListOrders.as_view()(request).data == [names[0]]


def test_async_access_callback_fails_closed():
    from django.core.checks import run_checks
    from django.test import RequestFactory

    from django_tenant_alias.access import check_access
    from django_tenant_alias.context import _scope

    async def deny(user, name):
        return False

    request = RequestFactory().get("/")
    request.user = object()
    with (
        override_settings(TENANT_ALIAS_ACCESS_CHECK=deny),
        _scope("a", "dta_a", authorized=False),
    ):
        assert check_access(request) is False
        assert "tenant_alias.E001" in {message.id for message in run_checks()}
