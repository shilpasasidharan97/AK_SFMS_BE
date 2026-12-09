from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.utils import timezone
from .models import SalaryPayment, AdvanceLoan
from finance.ledger_services import cascade_ledger_from

@receiver(post_save, sender=SalaryPayment)
def salary_payment_saved(sender, instance, **kwargs):
    if instance.payment_date:
        cascade_ledger_from(timezone.localdate(instance.payment_date))

@receiver(post_delete, sender=SalaryPayment)
def salary_payment_deleted(sender, instance, **kwargs):
    if instance.payment_date:
        cascade_ledger_from(timezone.localdate(instance.payment_date))

@receiver(post_save, sender=AdvanceLoan)
def advance_saved(sender, instance, **kwargs):
    if instance.date:
        cascade_ledger_from(instance.date)

@receiver(post_delete, sender=AdvanceLoan)
def advance_deleted(sender, instance, **kwargs):
    if instance.date:
        cascade_ledger_from(instance.date)
