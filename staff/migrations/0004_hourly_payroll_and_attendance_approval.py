# Generated migration for hourly payroll, shift hours, and attendance approval workflow

from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def migrate_monthly_to_hourly(apps, schema_editor):
    StaffProfile = apps.get_model('staff', 'StaffProfile')
    AttendanceRecord = apps.get_model('staff', 'AttendanceRecord')
    SalarySlip = apps.get_model('staff', 'SalarySlip')

    # 1. Convert StaffProfile base_salary -> hourly_rate (approx monthly / (30 * 12))
    for profile in StaffProfile.objects.all():
        base = profile.base_salary or Decimal('0.00')
        profile.hourly_rate = (base / Decimal('360.00')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        profile.full_day_hours = Decimal('12.00')
        profile.half_day_hours = Decimal('6.00')
        profile.save(update_fields=['hourly_rate', 'full_day_hours', 'half_day_hours'])

    # 2. Backfill AttendanceRecord hours_worked and normalize HALFDAY -> HALF
    for rec in AttendanceRecord.objects.all():
        if rec.status == 'HALFDAY':
            rec.status = 'HALF'
        if rec.status == 'PRESENT':
            rec.hours_worked = Decimal('12.00')
        elif rec.status == 'HALF':
            rec.hours_worked = Decimal('6.00')
        else:
            rec.hours_worked = Decimal('0.00')
        rec.leave_type = ''
        rec.approval_status = 'APPROVED'
        rec.save(update_fields=['status', 'hours_worked', 'leave_type', 'approval_status'])

    # 3. Backfill SalarySlip total_hours and hourly_rate_snapshot
    for slip in SalarySlip.objects.select_related('staff').all():
        present_days = Decimal(str(slip.present_days or 0))
        slip.total_hours = (present_days * Decimal('12.00')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        slip.hourly_rate_snapshot = slip.staff.hourly_rate if slip.staff else Decimal('0.00')
        slip.save(update_fields=['total_hours', 'hourly_rate_snapshot'])


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('staff', '0003_alter_salaryslip_present_days'),
    ]

    operations = [
        migrations.AddField(
            model_name='staffprofile',
            name='hourly_rate',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=10),
        ),
        migrations.AddField(
            model_name='staffprofile',
            name='full_day_hours',
            field=models.DecimalField(decimal_places=2, default=Decimal('12.00'), max_digits=4),
        ),
        migrations.AddField(
            model_name='staffprofile',
            name='half_day_hours',
            field=models.DecimalField(decimal_places=2, default=Decimal('6.00'), max_digits=4),
        ),
        migrations.AddField(
            model_name='attendancerecord',
            name='hours_worked',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=5),
        ),
        migrations.AddField(
            model_name='attendancerecord',
            name='approval_status',
            field=models.CharField(
                choices=[
                    ('APPROVED', 'Approved'),
                    ('PENDING', 'Pending Approval'),
                    ('PENDING_EDIT', 'Pending Edit Approval'),
                    ('REJECTED', 'Rejected'),
                ],
                db_index=True,
                default='APPROVED',
                max_length=15,
            ),
        ),
        migrations.AddField(
            model_name='attendancerecord',
            name='pending_status',
            field=models.CharField(
                blank=True,
                choices=[
                    ('PRESENT', 'Full Day'),
                    ('HALF', 'Half Day'),
                    ('CUSTOM', 'Custom Hours'),
                    ('ABSENT', 'Absent'),
                    ('LEAVE', 'Leave'),
                ],
                default='',
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name='attendancerecord',
            name='pending_hours_worked',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=5, null=True),
        ),
        migrations.AddField(
            model_name='attendancerecord',
            name='submitted_by',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='submitted_attendance',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name='attendancerecord',
            name='reviewed_by',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='reviewed_attendance',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name='attendancerecord',
            name='reviewed_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='salaryslip',
            name='hourly_rate_snapshot',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=10),
        ),
        migrations.AddField(
            model_name='salaryslip',
            name='total_hours',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=6),
        ),
        migrations.RunPython(migrate_monthly_to_hourly, reverse_noop),
        migrations.AlterField(
            model_name='attendancerecord',
            name='status',
            field=models.CharField(
                choices=[
                    ('PRESENT', 'Full Day'),
                    ('HALF', 'Half Day'),
                    ('CUSTOM', 'Custom Hours'),
                    ('ABSENT', 'Absent'),
                    ('LEAVE', 'Leave'),
                ],
                max_length=10,
            ),
        ),
        migrations.RemoveField(
            model_name='staffprofile',
            name='base_salary',
        ),
        migrations.AlterField(
            model_name='staffprofile',
            name='hourly_rate',
            field=models.DecimalField(decimal_places=2, max_digits=10),
        ),
    ]
