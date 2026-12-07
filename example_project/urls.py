from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import path

from django_tenant_alias.access import tenant_access_required

from .orders.models import Order


@tenant_access_required
def order_detail(request, pk):
    order = get_object_or_404(Order, pk=pk)
    return JsonResponse({"description": order.description})


@tenant_access_required
async def async_order_detail(request, pk):
    from django.shortcuts import aget_object_or_404

    order = await aget_object_or_404(Order, pk=pk)
    return JsonResponse({"description": order.description})


urlpatterns = [
    path("orders/<int:pk>/", order_detail),
    path("async-orders/<int:pk>/", async_order_detail),
]
