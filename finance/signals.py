from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from .models import DailyBilling, Purchase, Expense, BalanceAdjustment
from .ledger_services import cascade_ledger_from

@receiver(post_save, sender=DailyBilling)
def billing_saved(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)

@receiver(post_delete, sender=DailyBilling)
def billing_deleted(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)

@receiver(post_save, sender=Purchase)
def purchase_saved(sender, instance, **kwargs):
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
