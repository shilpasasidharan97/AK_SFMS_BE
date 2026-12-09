import uuid
from django.db import models
from finance.models import ExpenseCategory


class Designation(models.Model):
    ROLE_CHOICES = (
        ('MANAGER', 'Manager'),
        ('STAFF', 'Staff'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    default_role = models.CharField(max_length=15, choices=ROLE_CHOICES, default='STAFF')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Staff Designation'
        verbose_name_plural = 'Staff Designations'

    def __str__(self):
        return f"{self.name} ({self.default_role})"


class DefaultExpenseCategory(ExpenseCategory):
    """
    Proxy model so Expense Categories (with System Lock & Quick List controls)
    are managed together under 'System Defaults & Config' in Django Super Admin.
    """
    class Meta:
        proxy = True
        verbose_name = 'Expense Category'
        verbose_name_plural = 'Expense Categories'


class VendorType(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Vendor Type'
        verbose_name_plural = 'Vendor Types'

    def __str__(self):
        return self.name
