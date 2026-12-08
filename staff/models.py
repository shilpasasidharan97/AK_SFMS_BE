import uuid
from django.db import models
from django.conf import settings

class StaffProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='staff_profile')
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=10)
    designation = models.CharField(max_length=100)
    join_date = models.DateField()
    base_salary = models.DecimalField(max_digits=12, decimal_places=2)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} ({self.designation}) - {'Active' if self.is_active else 'Inactive'}"


class AttendanceRecord(models.Model):
    STATUS_CHOICES = (
        ('PRESENT', 'Present'),
        ('ABSENT', 'Absent'),
        ('HALF', 'Half-Day'),
        ('HALFDAY', 'Half-Day'),
        ('LEAVE', 'Leave'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField(db_index=True)
    staff = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name='attendance_records')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    leave_type = models.CharField(max_length=15, blank=True, default='')
    is_locked = models.BooleanField(default=False)

    class Meta:
        unique_together = ('date', 'staff')

    def __str__(self):
        return f"{self.date} - {self.staff.name}: {self.status}"


class AdvanceLoan(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField(db_index=True)
    staff = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name='loans')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.TextField(blank=True)
    monthly_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    total_repaid = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    remaining_balance = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    is_deducted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self.amount is not None and self.total_repaid is not None:
            self.remaining_balance = self.amount - self.total_repaid
            self.is_deducted = self.remaining_balance <= 0
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.date} - {self.staff.name}: ₹{self.amount} (Remaining: ₹{self.remaining_balance})"


class SalarySlip(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    staff = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name='salary_slips')
    month = models.CharField(max_length=7, db_index=True) # Format YYYY-MM
    working_days = models.IntegerField()
    present_days = models.DecimalField(max_digits=4, decimal_places=1, default=0.0)
    gross = models.DecimalField(max_digits=12, decimal_places=2)
    advance_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    other_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    net = models.DecimalField(max_digits=12, decimal_places=2)
    is_paid = models.BooleanField(default=False)
    payment_date = models.DateTimeField(null=True, blank=True)
    payment_mode = models.CharField(max_length=20, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        unique_together = ('staff', 'month')

    def __str__(self):
        status = "Paid" if self.is_paid else "Pending"
        return f"{self.month} - {self.staff.name}: Net ₹{self.net} ({status})"
