from rest_framework.permissions import BasePermission

from .access import check_access


class TenantAccessPermission(BasePermission):
    """Require an authorized tenant for this DRF endpoint."""

    def has_permission(self, request, view):
        return check_access(request)
