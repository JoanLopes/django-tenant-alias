from django.core.management import BaseCommand, CommandError, call_command
from django.db import connections
from django.db.migrations.executor import MigrationExecutor

from ..conf import shared_alias
from ..context import _scope
from ..lifecycle import catalog, management_alias, management_lock, verify_owner
from ..models import Tenant


def require_migrated(alias):
    executor = MigrationExecutor(connections[alias])
    executor.loader.check_consistent_history(connections[alias])
    plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
    if plan:
        raise CommandError(
            f"Pending migrations on {alias}: {', '.join(str(m) for m, _ in plan)}"
        )


class FleetCommand(BaseCommand):
    def visit(self, tenant, alias, options):
        raise NotImplementedError

    def visit_shared(self, alias, options):
        pass

    def handle(self, **options):
        failures = []
        with management_lock():
            self.visit_shared(shared_alias(), options)
            tenants = list(
                catalog().filter(status=Tenant.Status.READY.value).order_by("name")
            )
            for tenant in tenants:
                alias = None
                try:
                    alias = management_alias(tenant)
                    verify_owner(tenant, alias)
                    with _scope(tenant.name, alias, authorized=True):
                        self.visit(tenant, alias, options)
                    self.stdout.write(f"{tenant.name}: OK")
                except Exception as exc:
                    failures.append(tenant.name)
                    self.stderr.write(f"{tenant.name}: {exc}")
                finally:
                    if alias:
                        connections[alias].close()
        if failures:
            raise CommandError(f"Failed tenants: {', '.join(failures)}")


class MigrateFleet(FleetCommand):
    help = "Migrate the shared database followed by every ready tenant."

    def add_arguments(self, parser):
        parser.add_argument(
            "--check",
            action="store_true",
            help="Report unapplied migrations without writing.",
        )

    def migrate(self, alias, options):
        if not options["check"]:
            call_command(
                "migrate",
                database=alias,
                interactive=False,
                verbosity=options["verbosity"],
                stdout=self.stdout,
            )
        require_migrated(alias)

    def visit_shared(self, alias, options):
        self.migrate(alias, options)

    def visit(self, tenant, alias, options):
        self.migrate(alias, options)
