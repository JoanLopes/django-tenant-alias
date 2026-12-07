import uuid

from django.core.validators import RegexValidator
from django.db import models


class Tenant(models.Model):
    class Status(models.TextChoices):
        PROVISIONING = "provisioning"
        READY = "ready"
        FAILED = "failed"
        DISABLED = "disabled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(
        max_length=48,
        unique=True,
        validators=[
            RegexValidator(
                r"\A[a-z][a-z0-9_]*\Z", "Use lowercase letters, digits and underscores."
            )
        ],
    )
    status = models.CharField(
        max_length=16, choices=Status, default=Status.PROVISIONING.value
    )
    storage_created = models.BooleanField(default=False, editable=False)

    @property
    def storage_name(self):
        return f"dta_{self.id.hex}"
