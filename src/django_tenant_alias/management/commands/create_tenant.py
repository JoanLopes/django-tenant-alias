from django.core.management import BaseCommand

from ...lifecycle import provision


class Command(BaseCommand):
    help = "Create and migrate a tenant database."

    def add_arguments(self, parser):
        parser.add_argument("name")
        parser.add_argument("--resume", action="store_true")

    def handle(self, name, resume, **options):
        provision(name, resume=resume)
