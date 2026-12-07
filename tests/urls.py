from django.http import HttpResponse
from django.urls import path

from example_project.orders.models import Order
from example_project.urls import urlpatterns as example_patterns


def unguarded(request):
    return HttpResponse(Order.objects.count())


urlpatterns = [*example_patterns, path("unguarded/", unguarded)]
