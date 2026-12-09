# Generated migration adding payment_mode to AdvanceLoan

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('staff', '0006_move_designation_to_defaults'),
    ]

    operations = [
        migrations.AddField(
            model_name='advanceloan',
            name='payment_mode',
            field=models.CharField(
                choices=[('CASH', 'Cash Drawer'), ('BANK_TRANSFER', 'Bank Payout')],
                default='CASH',
                max_length=20,
            ),
        ),
    ]
