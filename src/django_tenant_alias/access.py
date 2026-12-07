from functools import wraps

from asgiref.sync import iscoroutinefunction, sync_to_async
from django.core.exceptions import PermissionDenied

from .conf import hook, synchronous_callback
from .context import _set_access, current_tenant


def check_access(request):
    name = current_tenant()
    check = hook("TENANT_ALIAS_ACCESS_CHECK")
    if not name:
        return False
    _set_access(False)
    if not synchronous_callback(check) or check(request.user, name) is not True:
        return False
    _set_access(True)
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
