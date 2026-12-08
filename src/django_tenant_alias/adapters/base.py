from abc import ABC, abstractmethod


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
