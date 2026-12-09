from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('finance', '0005_expense_vendor_payment'),
    ]

    operations = [
        migrations.AddField(
            model_name='cashledger',
            name='customer_receipts_total',
            field=models.DecimalField(decimal_places=2, default=0.0, max_digits=12),
        ),
    ]
