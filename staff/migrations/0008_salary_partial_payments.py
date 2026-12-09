# Generated migration for partial salary payments (SalaryPayment model + SalarySlip.amount_paid)

import uuid
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


def backfill_paid_salary_slips(apps, schema_editor):
    SalarySlip = apps.get_model('staff', 'SalarySlip')
    SalaryPayment = apps.get_model('staff', 'SalaryPayment')

    for slip in SalarySlip.objects.filter(is_paid=True):
        slip.amount_paid = slip.net
        slip.save(update_fields=['amount_paid'])
        if slip.net > Decimal('0.00'):
            SalaryPayment.objects.create(
                salary_slip=slip,
                amount=slip.net,
                payment_date=slip.payment_date or django.utils.timezone.now(),
                payment_mode=slip.payment_mode or 'CASH',
                notes=slip.notes or '',
            )


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('staff', '0007_advanceloan_payment_mode'),
    ]

    operations = [
        migrations.AddField(
            model_name='salaryslip',
            name='amount_paid',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=12),
        ),
        migrations.CreateModel(
            name='SalaryPayment',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=12)),
                ('payment_date', models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ('payment_mode', models.CharField(choices=[('CASH', 'Cash Drawer'), ('BANK_TRANSFER', 'Bank Payout')], max_length=20)),
                ('notes', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='salary_payments', to=settings.AUTH_USER_MODEL)),
                ('salary_slip', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='payments', to='staff.salaryslip')),
            ],
            options={
                'ordering': ['payment_date'],
            },
        ),
        migrations.RunPython(backfill_paid_salary_slips, reverse_noop),
    ]
