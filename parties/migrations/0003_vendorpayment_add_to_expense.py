from django.db import migrations, models


def backfill_add_to_expense(apps, schema_editor):
    VendorPayment = apps.get_model('parties', 'VendorPayment')
    Expense = apps.get_model('finance', 'Expense')
    linked_ids = set(
        Expense.objects.filter(vendor_payment_id__isnull=False).values_list('vendor_payment_id', flat=True)
    )
    if linked_ids:
        VendorPayment.objects.filter(id__in=linked_ids).update(add_to_expense=True)


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('finance', '0005_expense_vendor_payment'),
        ('parties', '0002_vendor_type_fk'),
    ]

    operations = [
        migrations.AddField(
            model_name='vendorpayment',
            name='add_to_expense',
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(backfill_add_to_expense, reverse_noop),
    ]
