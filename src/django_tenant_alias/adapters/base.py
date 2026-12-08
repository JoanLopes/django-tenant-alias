import re
from abc import ABC, abstractmethod
from hashlib import sha256

from django.core.exceptions import ImproperlyConfigured


def validate_storage_name(storage, engine):
    if not re.fullmatch(r"dta_[0-9a-f]{32}", storage):
        raise ImproperlyConfigured(f"Invalid {engine} tenant storage identifier")


def lock_name(catalog_name):
    return sha256(("django-tenant-alias:" + catalog_name).encode()).hexdigest()


class StorageAdapter(ABC):
    """Engine-specific tenant storage provisioning and connection behavior."""

    @abstractmethod
    def connection_settings(self, config, storage):
        raise NotImplementedError

    @abstractmethod
    def storage_exists(self, connection, storage):
        raise NotImplementedError

    @abstractmethod
    def create_storage(self, connection, storage):
        raise NotImplementedError

    @abstractmethod
    def migration_lock(self, connection, catalog_name):
        raise NotImplementedError

    def validate_storage_location(self, source, destination):
        """Ensure administrative and runtime aliases address the same store."""
