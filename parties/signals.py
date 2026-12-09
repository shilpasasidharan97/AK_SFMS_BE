from decimal import Decimal
from django.db.models import Sum
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from finance.ledger_services import cascade_ledger_from
from finance.models import Purchase, Expense, ExpenseCategory
from .models import VendorPayment, CustomerSale, CustomerPayment


@receiver(post_save, sender=VendorPayment)
def vendor_payment_saved(sender, instance, **kwargs):
    # Add to daily Expenses only when explicitly chosen (add_to_expense=True).
    # All VendorPayments always update CashLedger (with 'Vendor Payments' excluded from expense_total to prevent double-counting).
    if instance.add_to_expense:
        category, _ = ExpenseCategory.objects.get_or_create(
            name='Vendor Payments',
            defaults={'is_fixed': False, 'is_system': True, 'show_in_quick_expense': False},
        )
        mode_label = instance.get_payment_mode_display()
        desc = f"Vendor payment ({mode_label})"
        if instance.notes:
            desc = f"{desc}: {instance.notes}"

        Expense.objects.update_or_create(
            vendor_payment=instance,
            defaults={
                'date': instance.date,
                'category': category,
                'paid_to': instance.vendor.name,
                'description': desc,
                'amount': instance.amount,
                'note': instance.notes or '',
                'created_by': instance.created_by,
            },
        )
    else:
        Expense.objects.filter(vendor_payment=instance).delete()

    cascade_ledger_from(instance.date)


@receiver(post_delete, sender=VendorPayment)
def vendor_payment_deleted(sender, instance, **kwargs):
    if instance.purchase_id:
        total_paid = (
            VendorPayment.objects.filter(purchase_id=instance.purchase_id)
            .aggregate(total=Sum('amount'))['total']
            or Decimal('0.00')
        )
        Purchase.objects.filter(pk=instance.purchase_id).update(amount_paid=total_paid)
    cascade_ledger_from(instance.date)


@receiver(post_save, sender=CustomerSale)
def customer_sale_saved(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)


@receiver(post_delete, sender=CustomerSale)
def customer_sale_deleted(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)


@receiver(post_save, sender=CustomerPayment)
def customer_payment_saved(sender, instance, **kwargs):
    cascade_ledger_from(instance.date)


@receiver(post_delete, sender=CustomerPayment)
def customer_payment_deleted(sender, instance, **kwargs):
    if instance.sale_id:
        total_paid = (
            CustomerPayment.objects.filter(sale_id=instance.sale_id)
            .aggregate(total=Sum('amount'))['total']
            or Decimal('0.00')
        )
        CustomerSale.objects.filter(pk=instance.sale_id).update(amount_paid=total_paid)
    cascade_ledger_from(instance.date)
