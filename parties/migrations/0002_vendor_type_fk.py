from django.db import migrations, models
import django.db.models.deletion


LEGACY_MAP = {
    'SUPPLIER': 'Supplier',
    'MARKET': 'Market Vendor',
    'WHOLESALER': 'Wholesaler',
}


def migrate_vendor_types_forward(apps, schema_editor):
    Vendor = apps.get_model('parties', 'Vendor')
    VendorType = apps.get_model('defaults', 'VendorType')

    for vendor in Vendor.objects.all():
        legacy_code = (vendor.vendor_type_legacy or '').strip()
        target_name = LEGACY_MAP.get(legacy_code, legacy_code or 'Supplier')
        vt, _ = VendorType.objects.get_or_create(name=target_name, defaults={'is_active': True})
        vendor.vendor_type = vt
        vendor.save(update_fields=['vendor_type'])


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('defaults', '0002_vendortype'),
        ('parties', '0001_initial'),
    ]

    operations = [
        migrations.RenameField(
            model_name='vendor',
            old_name='vendor_type',
            new_name='vendor_type_legacy',
        ),
        migrations.AddField(
            model_name='vendor',
            name='vendor_type',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='vendors',
                to='defaults.vendortype',
            ),
        ),
        migrations.RunPython(migrate_vendor_types_forward, reverse_noop),
        migrations.RemoveField(
            model_name='vendor',
            name='vendor_type_legacy',
        ),
        migrations.AlterField(
            model_name='vendor',
            name='vendor_type',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='vendors',
                to='defaults.vendortype',
            ),
        ),
    ]
