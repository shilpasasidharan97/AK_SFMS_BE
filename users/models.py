import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser

class CustomUser(AbstractUser):
    ROLE_CHOICES = (
        ('OWNER', 'Owner'),
        ('MANAGER', 'Manager'),
        ('STAFF', 'Staff'),
        ('DEFAULT', 'Default Restricted'),
    )
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, blank=True, null=True)
    name = models.CharField(max_length=150, blank=True)
    role = models.CharField(max_length=15, choices=ROLE_CHOICES, default='DEFAULT')
    designation = models.ForeignKey(
        'defaults.Designation',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='users',
        help_text="Staff designation. Access level (Manager/Staff) is derived automatically from this designation.",
    )
    is_first_login = models.BooleanField(default=True)

    # Use username for login
    username = models.CharField(max_length=150, unique=True)

    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = []

    def save(self, *args, **kwargs):
        if self.email is not None:
            self.email = self.email.strip() or None
        super().save(*args, **kwargs)

    @property
    def designation_name(self):
        if self.role == 'OWNER':
            return 'Owner'
        if self.designation_id:
            return self.designation.name
        staff_profile = getattr(self, 'staff_profile', None)
        if staff_profile and staff_profile.designation_id:
            return staff_profile.designation.name
        return self.get_role_display()

    def __str__(self):
        return f"{self.username} ({self.designation_name})"


class OwnerUser(CustomUser):
    class Meta:
        proxy = True
        verbose_name = 'Shop Owner'
        verbose_name_plural = 'Shop Owners'


class StaffUser(CustomUser):
    class Meta:
        proxy = True
        verbose_name = 'Staff Account'
        verbose_name_plural = 'Staff Accounts'
