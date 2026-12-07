from asgiref.sync import iscoroutinefunction, sync_to_async
from django.http import Http404
from django.utils.decorators import sync_and_async_middleware

from .context import _scope
from .lifecycle import runtime_alias
from .models import Tenant


def _resolve(request):
    name = request.headers.get("X-Tenant")
    if name is None:
        return None, None
    try:
        return name, runtime_alias(name)
    except Tenant.DoesNotExist as exc:
        raise Http404("Unknown or unavailable tenant") from exc


@sync_and_async_middleware
def tenant_middleware(get_response):
    if iscoroutinefunction(get_response):

        async def middleware(request):
            selection = await sync_to_async(_resolve)(request)
            with _scope(*selection, authorized=False):
                return await get_response(request)
    else:

        def middleware(request):
            with _scope(*_resolve(request), authorized=False):
                return get_response(request)

    return middleware
