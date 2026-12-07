from django.db import models


class Order(models.Model):
    description = models.CharField(max_length=80)
    tags = models.ManyToManyField("Tag", blank=True)


class Tag(models.Model):
    label = models.CharField(max_length=80)
