from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from .models import SalarySlip
from finance.ledger_services import cascade_ledger_from

@receiver(post_save, sender=SalarySlip)
def salary_saved(sender, instance, **kwargs):
    if instance.is_paid and instance.payment_date:
        cascade_ledger_from(instance.payment_date.date())

@receiver(post_delete, sender=SalarySlip)
def salary_deleted(sender, instance, **kwargs):
    if instance.is_paid and instance.payment_date:
        cascade_ledger_from(instance.payment_date.date())
