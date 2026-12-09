import uuid
from django.db import migrations, models


INITIAL_VENDOR_TYPES = ['Supplier', 'Market Vendor', 'Wholesaler']


def seed_vendor_types(apps, schema_editor):
    VendorType = apps.get_model('defaults', 'VendorType')
    for name in INITIAL_VENDOR_TYPES:
        VendorType.objects.get_or_create(name=name, defaults={'is_active': True})


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('defaults', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='VendorType',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('name', models.CharField(max_length=100, unique=True)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'verbose_name': 'Vendor Type',
                'verbose_name_plural': 'Vendor Types',
                'ordering': ['name'],
            },
        ),
        migrations.RunPython(seed_vendor_types, reverse_noop),
    ]
