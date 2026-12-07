import argparse
from unittest.mock import patch

from django.core.management import (
    BaseCommand,
    CommandError,
    get_commands,
    load_command_class,
)
from django.db import connections

from ...context import _scope
from ...lifecycle import runtime_alias
from ...models import Tenant


class Command(BaseCommand):
    help = "Run a Django command inside a ready tenant's scope."

    def add_arguments(self, parser):
        parser.add_argument(
            "arguments", nargs=argparse.REMAINDER, metavar="TENANT COMMAND [ARGS ...]"
        )

    def handle(self, arguments, **options):
        if len(arguments) < 2:
            raise CommandError("Expected a tenant and a command")
        tenant, command, *arguments = arguments
        try:
            alias = runtime_alias(tenant)
        except Tenant.DoesNotExist as exc:
            raise CommandError(f"Unknown or unavailable tenant: {tenant}") from exc
        try:
            app = get_commands().get(command)
            if not app:
                raise CommandError(f"Unknown command: {command}")
            inner = load_command_class(app, command)
            parser = inner.create_parser("django", command)
            if any("--database" in action.option_strings for action in parser._actions):
                arguments = ["--database", alias, *arguments]
                if parser.parse_args(arguments).database != alias:
                    raise CommandError(
                        "The database option conflicts with the selected tenant"
                    )
            with _scope(tenant, alias, authorized=True):
                connection = connections[alias]
                if command == "dbshell" and connection.vendor == "postgresql":
                    from django.db.backends.postgresql.client import DatabaseClient

                    class TenantDatabaseClient(DatabaseClient):
                        @classmethod
                        def settings_to_cmd_args_env(cls, settings_dict, parameters):
                            args, env = super().settings_to_cmd_args_env(
                                settings_dict, parameters
                            )
                            env = dict(env or {})
                            env["PGOPTIONS"] = settings_dict["OPTIONS"]["options"]
                            return args, env

                    with patch.object(
                        connection, "client", TenantDatabaseClient(connection)
                    ):
                        inner.run_from_argv(["django", command, *arguments])
                else:
                    inner.run_from_argv(["django", command, *arguments])
        finally:
            connections[alias].close()
