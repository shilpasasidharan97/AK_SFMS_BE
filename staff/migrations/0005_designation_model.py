# Generated migration to convert StaffProfile.designation into a Designation model managed via Super Admin

import uuid
from django.db import migrations, models
import django.db.models.deletion


DEFAULT_DESIGNATIONS = [
    ('Cashier', 'STAFF'),
    ('Manager', 'MANAGER'),
    ('Delivery Associate', 'STAFF'),
    ('Security Guard', 'STAFF'),
    ('Helper', 'STAFF'),
]


def seed_and_link_designations(apps, schema_editor):
    Designation = apps.get_model('staff', 'Designation')
    StaffProfile = apps.get_model('staff', 'StaffProfile')

    # 1. Ensure baseline designations exist
    desig_map = {}
    for name, role in DEFAULT_DESIGNATIONS:
        obj, _ = Designation.objects.get_or_create(
            name=name,
            defaults={'default_role': role, 'is_active': True},
        )
        desig_map[name.lower()] = obj

    # 2. Migrate every existing StaffProfile text designation -> Designation FK
    for profile in StaffProfile.objects.all():
        raw_name = (profile.designation_legacy or '').strip() or 'Helper'
        key = raw_name.lower()
        desig_obj = desig_map.get(key)
        if not desig_obj:
            default_role = 'MANAGER' if 'MANAGER' in raw_name.upper() else 'STAFF'
            desig_obj, _ = Designation.objects.get_or_create(
                name=raw_name,
                defaults={'default_role': default_role, 'is_active': True},
            )
            desig_map[key] = desig_obj
        profile.designation = desig_obj
        profile.save(update_fields=['designation'])


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('staff', '0004_hourly_payroll_and_attendance_approval'),
    ]

    operations = [
        migrations.CreateModel(
            name='Designation',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('name', models.CharField(max_length=100, unique=True)),
                ('default_role', models.CharField(choices=[('MANAGER', 'Manager'), ('STAFF', 'Staff')], default='STAFF', max_length=15)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'ordering': ['name'],
            },
        ),
        migrations.RenameField(
            model_name='staffprofile',
            old_name='designation',
            new_name='designation_legacy',
        ),
        migrations.AddField(
            model_name='staffprofile',
            name='designation',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='staff_profiles',
                to='staff.designation',
            ),
        ),
        migrations.RunPython(seed_and_link_designations, reverse_noop),
        migrations.RemoveField(
            model_name='staffprofile',
            name='designation_legacy',
        ),
        migrations.AlterField(
            model_name='staffprofile',
            name='designation',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='staff_profiles',
                to='staff.designation',
            ),
        ),
    ]
