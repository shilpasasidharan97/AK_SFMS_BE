import uuid
from decimal import Decimal
from django.db import models
from django.conf import settings
from django.utils import timezone
from defaults.models import Designation


class StaffProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='staff_profile')
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=10)
    designation = models.ForeignKey(Designation, on_delete=models.PROTECT, related_name='staff_profiles')
    join_date = models.DateField()
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2)
    full_day_hours = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal('12.00'))
    half_day_hours = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal('6.00'))
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        desig_name = self.designation.name if self.designation_id else 'Unassigned'
        return f"{self.name} ({desig_name}) - ₹{self.hourly_rate}/hr ({'Active' if self.is_active else 'Inactive'})"


class AttendanceRecord(models.Model):
    STATUS_CHOICES = (
        ('PRESENT', 'Full Day'),
        ('HALF', 'Half Day'),
        ('CUSTOM', 'Custom Hours'),
        ('ABSENT', 'Absent'),
        ('LEAVE', 'Leave'),
    )
    APPROVAL_STATUS_CHOICES = (
        ('APPROVED', 'Approved'),
        ('PENDING', 'Pending Approval'),
        ('PENDING_EDIT', 'Pending Edit Approval'),
        ('REJECTED', 'Rejected'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField(db_index=True)
    staff = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name='attendance_records')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    hours_worked = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    leave_type = models.CharField(max_length=15, blank=True, default='')
    is_locked = models.BooleanField(default=False)

    # Admin approval workflow fields
    approval_status = models.CharField(max_length=15, choices=APPROVAL_STATUS_CHOICES, default='APPROVED', db_index=True)
    pending_status = models.CharField(max_length=10, choices=STATUS_CHOICES, blank=True, default='')
    pending_hours_worked = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='submitted_attendance'
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_attendance'
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('date', 'staff')

    def __str__(self):
        return f"{self.date} - {self.staff.name}: {self.status} ({self.hours_worked}h) [{self.approval_status}]"


class AdvanceLoan(models.Model):
    PAYMENT_MODE_CHOICES = (
        ('CASH', 'Cash Drawer'),
        ('BANK_TRANSFER', 'Bank Payout'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField(db_index=True)
    staff = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name='loans')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_mode = models.CharField(max_length=20, choices=PAYMENT_MODE_CHOICES, default='CASH')
    reason = models.TextField(blank=True)
    monthly_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    total_repaid = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    remaining_balance = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    is_deducted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self.amount is not None and self.total_repaid is not None:
            self.remaining_balance = Decimal(str(self.amount)) - Decimal(str(self.total_repaid))
            self.is_deducted = self.remaining_balance <= Decimal('0.00')
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.date} - {self.staff.name}: ₹{self.amount} (Remaining: ₹{self.remaining_balance})"


class SalarySlip(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    staff = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name='salary_slips')
    month = models.CharField(max_length=7, db_index=True) # Format YYYY-MM
    working_days = models.IntegerField()
    present_days = models.DecimalField(max_digits=4, decimal_places=1, default=0.0)
    hourly_rate_snapshot = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    total_hours = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal('0.00'))
    gross = models.DecimalField(max_digits=12, decimal_places=2)
    advance_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    other_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    net = models.DecimalField(max_digits=12, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    is_paid = models.BooleanField(default=False)
    payment_date = models.DateTimeField(null=True, blank=True)
    payment_mode = models.CharField(max_length=20, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        unique_together = ('staff', 'month')

    @property
    def remaining_amount(self):
        rem = Decimal(str(self.net or 0)) - Decimal(str(self.amount_paid or 0))
        return max(Decimal('0.00'), rem)

    def __str__(self):
        status = "Paid" if self.is_paid else ("Partial" if self.amount_paid > 0 else "Pending")
        return f"{self.month} - {self.staff.name}: {self.total_hours}h @ ₹{self.hourly_rate_snapshot}/hr -> Net ₹{self.net} (Paid ₹{self.amount_paid}, {status})"


class SalaryPayment(models.Model):
    PAYMENT_MODE_CHOICES = (
        ('CASH', 'Cash Drawer'),
        ('BANK_TRANSFER', 'Bank Payout'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    salary_slip = models.ForeignKey(SalarySlip, on_delete=models.CASCADE, related_name='payments')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_date = models.DateTimeField(default=timezone.now, db_index=True)
    payment_mode = models.CharField(max_length=20, choices=PAYMENT_MODE_CHOICES)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='salary_payments'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['payment_date']

    def __str__(self):
        return f"{self.salary_slip.month} - {self.salary_slip.staff.name}: ₹{self.amount} ({self.payment_mode})"
