from .accounts.models import Membership


def can_access(user, tenant_name):
    return (
        user.is_authenticated
        and Membership.objects.filter(user=user, tenant__name=tenant_name).exists()
    )
