from django.core.management import BaseCommand, CommandError

from ...lifecycle import catalog, management_lock
from ...models import Tenant


class Command(BaseCommand):
    help = "Disable new work for a ready tenant."

    def add_arguments(self, parser):
        parser.add_argument("name")

    def handle(self, name, **options):
        with management_lock():
            if (
                not catalog()
                .filter(name=name, status=Tenant.Status.READY.value)
                .update(status=Tenant.Status.DISABLED.value)
            ):
                raise CommandError("Expected a ready tenant")
