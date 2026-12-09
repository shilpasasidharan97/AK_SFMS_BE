from decimal import Decimal
from django.db import migrations, models
import django.db.models.deletion


def backfill_purchase_amount_paid(apps, schema_editor):
    Purchase = apps.get_model('finance', 'Purchase')
    for purchase in Purchase.objects.all():
        if purchase.payment_mode != 'CREDIT':
            purchase.amount_paid = purchase.amount
            purchase.save(update_fields=['amount_paid'])


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('finance', '0003_expensecategory_system_and_quick_flags'),
        ('parties', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='purchase',
            name='amount_paid',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=12),
        ),
        migrations.AddField(
            model_name='purchase',
            name='vendor',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='purchases', to='parties.vendor'),
        ),
        migrations.AlterField(
            model_name='purchase',
            name='payment_mode',
            field=models.CharField(choices=[('CASH', 'Cash'), ('GPAY', 'GPay/UPI'), ('BANK_TRANSFER', 'Bank Payout'), ('CREDIT', 'Credit')], default='GPAY', max_length=15),
        ),
        migrations.RunPython(backfill_purchase_amount_paid, reverse_noop),
    ]
