from django.db import migrations, models
import django.db.models.deletion


def backfill_vendor_payment_expenses(apps, schema_editor):
    ExpenseCategory = apps.get_model('finance', 'ExpenseCategory')
    Expense = apps.get_model('finance', 'Expense')
    VendorPayment = apps.get_model('parties', 'VendorPayment')

    category, _ = ExpenseCategory.objects.get_or_create(
        name='Vendor Payments',
        defaults={'is_fixed': False, 'is_system': True, 'show_in_quick_expense': False},
    )

    mode_labels = {
        'CASH': 'Cash Drawer',
        'GPAY': 'GPay / UPI',
        'BANK_TRANSFER': 'Bank Payout',
    }

    for vp in VendorPayment.objects.select_related('vendor').exclude(payment_mode='BANK_TRANSFER'):
        if not Expense.objects.filter(vendor_payment_id=vp.id).exists():
            label = mode_labels.get(vp.payment_mode, vp.payment_mode)
            desc = f"Vendor payment ({label})"
            if vp.notes:
                desc = f"{desc}: {vp.notes}"
            Expense.objects.create(
                date=vp.date,
                category=category,
                vendor_payment_id=vp.id,
                paid_to=vp.vendor.name,
                description=desc,
                amount=vp.amount,
                note=vp.notes or '',
                created_by_id=vp.created_by_id,
            )


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('finance', '0004_purchase_vendor_and_amount_paid'),
        ('parties', '0002_vendor_type_fk'),
    ]

    operations = [
        migrations.AddField(
            model_name='expense',
            name='vendor_payment',
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='expense_entry',
                to='parties.vendorpayment',
            ),
        ),
        migrations.RunPython(backfill_vendor_payment_expenses, reverse_noop),
    ]
