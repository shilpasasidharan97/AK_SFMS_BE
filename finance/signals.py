from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from .models import DailyBilling, Purchase, Expense, ExpenseCategory, BalanceAdjustment
from .ledger_services import cascade_ledger_from

@receiver(post_save, sender=DailyBilling)
def billing_saved(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)

@receiver(post_delete, sender=DailyBilling)
def billing_deleted(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)

@receiver(post_save, sender=Purchase)
def purchase_saved(sender, instance, **kwargs):
    # Ad-hoc (non-vendor) purchases handle their optional Expense row here.
    # Vendor-linked purchases manage Expense via VendorPayment signals to avoid duplicates.
    if instance.vendor_id is None:
        if instance.payment_mode != 'CREDIT' and instance.add_to_expense:
            category, _ = ExpenseCategory.objects.get_or_create(
                name='Purchases',
                defaults={'is_fixed': False, 'is_system': True, 'show_in_quick_expense': False},
            )
            source = instance.purchased_from or instance.supplier_name or 'Shop Purchase'
            mode_label = instance.get_payment_mode_display()
            desc = f"Shop purchase ({mode_label}): {instance.description}"
            Expense.objects.update_or_create(
                purchase=instance,
                defaults={
                    'date': instance.date,
                    'category': category,
                    'paid_to': source,
                    'description': desc,
                    'amount': instance.amount,
                    'note': instance.note or '',
                    'created_by': instance.created_by,
                },
            )
        else:
            Expense.objects.filter(purchase=instance).delete()

    cascade_ledger_from(instance.date)

@receiver(post_delete, sender=Purchase)
def purchase_deleted(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)

@receiver(post_save, sender=Expense)
def expense_saved(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)

@receiver(post_delete, sender=Expense)
def expense_deleted(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)

@receiver(post_save, sender=BalanceAdjustment)
def adjustment_saved(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)

@receiver(post_delete, sender=BalanceAdjustment)
def adjustment_deleted(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)
