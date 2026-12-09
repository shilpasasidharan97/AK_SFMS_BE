# Generated migration for ExpenseCategory is_system lock and show_in_quick_expense flags

from django.db import migrations, models


SYSTEM_LOCKED_CATEGORIES = {'Rent', 'Electricity', 'Salaries', 'Miscellaneous'}
NON_QUICK_CATEGORIES = {'Rent', 'Electricity', 'Salaries'}


def backfill_category_flags(apps, schema_editor):
    ExpenseCategory = apps.get_model('finance', 'ExpenseCategory')
    for cat in ExpenseCategory.objects.all():
        cat.is_system = cat.name in SYSTEM_LOCKED_CATEGORIES
        cat.show_in_quick_expense = cat.name not in NON_QUICK_CATEGORIES
        cat.save(update_fields=['is_system', 'show_in_quick_expense'])


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('finance', '0002_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='expensecategory',
            name='is_system',
            field=models.BooleanField(
                default=False,
                help_text='System-locked categories cannot be deleted from the shop UI.',
            ),
        ),
        migrations.AddField(
            model_name='expensecategory',
            name='show_in_quick_expense',
            field=models.BooleanField(
                default=True,
                help_text='Show this category in the Dashboard Quick Expense dropdown.',
            ),
        ),
        migrations.RunPython(backfill_category_flags, reverse_noop),
    ]
