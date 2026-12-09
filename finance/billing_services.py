from decimal import Decimal
from django.db.models import Sum, Q
from .models import Expense, Purchase
from parties.models import CustomerSale, CustomerPayment, VendorPayment


def _dec(val):
    return Decimal(str(val or '0.00')).quantize(Decimal('0.01'))


def compute_billing_day_summary(date_obj):
    """
    Computes live read-only daily figures for DailyBilling on a given date:
    - credit_amount: unpaid customer credit generated from CustomerSale on date_obj
    - due_collection (total, cash, digital): credit repayments received on date_obj
      (excluding upfront payments on sales created on date_obj itself)
    - expenses_total & expense_breakdown: sum of all Expense rows on date_obj
      (regular expenses, Cash salaries, Vendor Payments with add_to_expense=True,
      Shop Purchases with add_to_expense=True) plus paid vs credit purchase indicators.
    """
    # 1. Customer Credit Amount generated on date_obj
    sales_on_date = CustomerSale.objects.filter(date=date_obj)
    total_customer_sales = sales_on_date.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    upfront_paid_on_date = (
        CustomerPayment.objects.filter(sale__in=sales_on_date, date=date_obj)
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    credit_amount = max(Decimal('0.00'), _dec(total_customer_sales) - _dec(upfront_paid_on_date))

    # 2. Due Collection received from credited customers on date_obj
    # Recoveries are payments with no linked sale (on-account) or linked to an earlier sale date
    recoveries_qs = CustomerPayment.objects.filter(date=date_obj).filter(
        Q(sale__isnull=True) | Q(sale__date__lt=date_obj)
    )
    due_collection_cash = _dec(
        recoveries_qs.filter(payment_mode='CASH').aggregate(total=Sum('amount'))['total']
    )
    due_collection_digital = _dec(
        recoveries_qs.exclude(payment_mode='CASH').aggregate(total=Sum('amount'))['total']
    )
    due_collection = _dec(due_collection_cash + due_collection_digital)

    # 3. Daily Expenses total & breakdown on date_obj (keyed on immutable system_code / FK links)
    day_expenses = Expense.objects.filter(date=date_obj)
    expenses_total = _dec(day_expenses.aggregate(total=Sum('amount'))['total'])

    salaries_q = Q(category__system_code='SALARIES')
    vendor_q = Q(vendor_payment__isnull=False) | Q(category__system_code='VENDOR_PAYMENTS')
    purchases_q = Q(purchase__isnull=False) | Q(category__system_code='PURCHASES')

    salaries_expense = _dec(
        day_expenses.filter(salaries_q).aggregate(total=Sum('amount'))['total']
    )
    vendor_payments_expense = _dec(
        day_expenses.filter(vendor_q).aggregate(total=Sum('amount'))['total']
    )
    shop_purchases_expense = _dec(
        day_expenses.filter(purchases_q).aggregate(total=Sum('amount'))['total']
    )
    regular_expenses = _dec(
        day_expenses.exclude(salaries_q | vendor_q | purchases_q)
        .aggregate(total=Sum('amount'))['total']
    )

    # 4. Informational Paid vs Credit purchases on date_obj
    vendor_paid_today = _dec(
        VendorPayment.objects.filter(date=date_obj).aggregate(total=Sum('amount'))['total']
    )
    adhoc_paid_today = _dec(
        Purchase.objects.filter(date=date_obj, vendor__isnull=True)
        .exclude(payment_mode='CREDIT')
        .aggregate(total=Sum('amount'))['total']
    )
    paid_purchases_total = _dec(vendor_paid_today + adhoc_paid_today)

    day_purchases = Purchase.objects.filter(date=date_obj)
    credit_purchases_total = Decimal('0.00')
    for p in day_purchases:
        credit_purchases_total += p.remaining_amount
    credit_purchases_total = _dec(credit_purchases_total)

    return {
        'credit_amount': credit_amount,
        'due_collection': due_collection,
        'due_collection_cash': due_collection_cash,
        'due_collection_digital': due_collection_digital,
        'expenses_total': expenses_total,
        'expense_breakdown': {
            'regular_expenses': f"{regular_expenses:.2f}",
            'salaries_expense': f"{salaries_expense:.2f}",
            'vendor_payments_expense': f"{vendor_payments_expense:.2f}",
            'shop_purchases_expense': f"{shop_purchases_expense:.2f}",
            'paid_purchases_total': f"{paid_purchases_total:.2f}",
            'credit_purchases_total': f"{credit_purchases_total:.2f}",
        },
    }
