from functools import wraps

from asgiref.sync import iscoroutinefunction, sync_to_async
from django.core.exceptions import PermissionDenied

from .conf import hook
from .context import _authorize, current_tenant


def check_access(request):
    name = current_tenant()
    check = hook("TENANT_ALIAS_ACCESS_CHECK")
    if not name or not check or not check(request.user, name):
        return False
    _authorize()
    return True


def tenant_access_required(view):
    if iscoroutinefunction(view):

        @wraps(view)
        async def async_view(request, *args, **kwargs):
            if not await sync_to_async(check_access)(request):
                raise PermissionDenied
            return await view(request, *args, **kwargs)

        return async_view

    @wraps(view)
    def sync_view(request, *args, **kwargs):
        if not check_access(request):
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return sync_view
