# Generated migration moving Designation ownership from staff app to defaults app

from django.db import migrations, models
import django.db.models.deletion


def copy_designations_to_defaults(apps, schema_editor):
    OldDesignation = apps.get_model('staff', 'Designation')
    NewDesignation = apps.get_model('defaults', 'Designation')

    for old in OldDesignation.objects.all():
        NewDesignation.objects.update_or_create(
            id=old.id,
            defaults={
                'name': old.name,
                'default_role': old.default_role,
                'is_active': old.is_active,
            }
        )


def relink_staff_profiles(apps, schema_editor):
    StaffProfile = apps.get_model('staff', 'StaffProfile')
    for profile in StaffProfile.objects.all():
        profile.designation_new_id = profile.designation_id
        profile.save(update_fields=['designation_new'])


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('defaults', '0001_initial'),
        ('staff', '0005_designation_model'),
    ]

    operations = [
        migrations.RunPython(copy_designations_to_defaults, reverse_noop),
        migrations.AddField(
            model_name='staffprofile',
            name='designation_new',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='staff_profiles',
                to='defaults.designation',
            ),
        ),
        migrations.RunPython(relink_staff_profiles, reverse_noop),
        migrations.RemoveField(
            model_name='staffprofile',
            name='designation',
        ),
        migrations.RenameField(
            model_name='staffprofile',
            old_name='designation_new',
            new_name='designation',
        ),
        migrations.AlterField(
            model_name='staffprofile',
            name='designation',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='staff_profiles',
                to='defaults.designation',
            ),
        ),
        migrations.DeleteModel(
            name='Designation',
        ),
    ]
