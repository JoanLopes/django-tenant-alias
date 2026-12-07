from django.core.management import call_command

from ..fleet import FleetCommand


class Command(FleetCommand):
    help = "List migrations on each ready tenant database."

    def visit(self, tenant, alias, options):
        self.stdout.write(f"{tenant.name} ({alias})")
        call_command("showmigrations", database=alias, stdout=self.stdout)
