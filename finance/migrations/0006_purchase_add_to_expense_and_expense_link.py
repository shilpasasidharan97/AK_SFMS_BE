from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('finance', '0005_expense_vendor_payment'),
    ]

    operations = [
        migrations.AddField(
            model_name='purchase',
            name='add_to_expense',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='expense',
            name='purchase',
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='expense_entry',
                to='finance.purchase',
            ),
        ),
    ]
