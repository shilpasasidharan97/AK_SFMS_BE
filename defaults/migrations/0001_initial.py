# Generated initial migration for defaults app (System Defaults & Config)

import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('finance', '0003_expensecategory_system_and_quick_flags'),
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
                'verbose_name': 'Staff Designation',
                'verbose_name_plural': 'Staff Designations',
                'ordering': ['name'],
            },
        ),
        migrations.CreateModel(
            name='DefaultExpenseCategory',
            fields=[],
            options={
                'verbose_name': 'Expense Category',
                'verbose_name_plural': 'Expense Categories',
                'proxy': True,
                'indexes': [],
                'constraints': [],
            },
            bases=('finance.expensecategory',),
        ),
    ]
