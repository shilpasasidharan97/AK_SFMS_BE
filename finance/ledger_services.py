from datetime import date as datetime_date, timedelta
from django.db import transaction
from django.db.models import Sum, Q
from decimal import Decimal
from .models import CashLedger, DailyBilling, Purchase, Expense, ExpenseCategory, BalanceAdjustment
from staff.models import SalaryPayment, AdvanceLoan
from parties.models import VendorPayment, CustomerSale, CustomerPayment

def get_previous_ledger_closing_balance(date_obj):
    """
    Finds the closing balance of the last ledger entry before date_obj.
    Defaults to 0.00 if no entries exist.
    """
    prev_ledger = CashLedger.objects.filter(date__lt=date_obj).order_by('-date').first()
    if prev_ledger:
        return prev_ledger.closing_balance
    return Decimal('0.00') # Base opening balance starts from zero

@transaction.atomic
def update_ledger_for_date(date_obj):
    """
    Recalculates totals and closing balance for a single date,
    and returns the CashLedger object.
    """
    # 1. Realized Billing Total (Total Sale - Unpaid Customer Credit + After 12 AM Cash Sale)
    billing = DailyBilling.objects.filter(date=date_obj).first()
    if billing:
        sales_on_date = CustomerSale.objects.filter(date=date_obj)
        total_cust_sales = sales_on_date.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        upfront_paid = (
            CustomerPayment.objects.filter(sale__in=sales_on_date, date=date_obj)
            .aggregate(total=Sum('amount'))['total']
            or Decimal('0.00')
        )
        live_credit = max(Decimal('0.00'), total_cust_sales - upfront_paid)
        realized_sales = max(Decimal('0.00'), billing.grand_total - live_credit)
        billing_total = realized_sales + (billing.after_12am_cash_sale or Decimal('0.00'))
    else:
        billing_total = Decimal('0.00')

    # 1b. Customer Credit Receipts Total (only payments marked include_in_ledger=True so counter sales aren't double-counted)
    customer_receipts_total = (
        CustomerPayment.objects.filter(date=date_obj, include_in_ledger=True)
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )

    # 2. Purchases Outflow Total (actual cash/digital payouts: vendor payments + non-credit ad-hoc purchases)
    vendor_paid = VendorPayment.objects.filter(date=date_obj).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    adhoc_paid = (
        Purchase.objects.filter(date=date_obj, vendor__isnull=True)
        .exclude(payment_mode='CREDIT')
        .aggregate(total=Sum('amount'))['total']
        or Decimal('0.00')
    )
    purchase_total = vendor_paid + adhoc_paid

    # 3. Expenses Total (exclude Salaries, Vendor Payments & Purchases by immutable system_code / FK links)
    expenses = (
        Expense.objects.filter(date=date_obj)
        .exclude(
            Q(category__system_code__in=ExpenseCategory.LEDGER_EXCLUDED_SYSTEM_CODES)
            | Q(vendor_payment__isnull=False)
            | Q(purchase__isnull=False)
        )
        .aggregate(total=Sum('amount'))
    )
    expense_total = expenses['total'] if expenses['total'] is not None else Decimal('0.00')

    # 4. Salary & Advance Payouts Total (both CASH and BANK_TRANSFER installments tracked in CashLedger)
    salaries = SalaryPayment.objects.filter(
        payment_date__date=date_obj
    ).aggregate(total=Sum('amount'))
    salary_payments_total = salaries['total'] if salaries['total'] is not None else Decimal('0.00')

    advances = AdvanceLoan.objects.filter(date=date_obj).aggregate(total=Sum('amount'))
    advances_total = advances['total'] if advances['total'] is not None else Decimal('0.00')

    salary_total = salary_payments_total + advances_total

    # 5. Adjustments Total
    adjustments = BalanceAdjustment.objects.filter(date=date_obj).aggregate(total=Sum('amount'))
    adjustments_total = adjustments['total'] if adjustments['total'] is not None else Decimal('0.00')

    # Get opening balance
    opening_balance = get_previous_ledger_closing_balance(date_obj)

    # Compute closing balance
    closing_balance = (
        opening_balance
        + billing_total
        + customer_receipts_total
        - purchase_total
        - expense_total
        - salary_total
        + adjustments_total
    )

    # Update or create Ledger
    ledger, created = CashLedger.objects.update_or_create(
        date=date_obj,
        defaults={
            'opening_balance': opening_balance,
            'billing_total': billing_total,
            'customer_receipts_total': customer_receipts_total,
            'purchase_total': purchase_total,
            'expense_total': expense_total,
            'salary_total': salary_total,
            'adjustments_total': adjustments_total,
            'closing_balance': closing_balance
        }
    )
    return ledger

@transaction.atomic
def cascade_ledger_from(start_date_obj):
    """
    Sequentially recalculates CashLedger opening/closing balances for start_date_obj
    and all subsequent ledger dates.
    """
    # Update the start date first
    update_ledger_for_date(start_date_obj)

    # Select all subsequent ledger dates that exist in the system
    # We select dates from DailyBilling, Purchases, Expenses, SalarySlips, BalanceAdjustments, or CashLedger itself
    subsequent_ledgers = CashLedger.objects.filter(date__gt=start_date_obj).order_by('date')
    
    for ledger in subsequent_ledgers:
        # Re-fetch previous closing balance
        prev_closing = get_previous_ledger_closing_balance(ledger.date)
        
        # Calculate new closing balance
        new_closing = (prev_closing + 
                       ledger.billing_total + 
                       ledger.customer_receipts_total - 
                       ledger.purchase_total - 
                       ledger.expense_total - 
                       ledger.salary_total + 
                       ledger.adjustments_total)
        
        # Update ledger
        ledger.opening_balance = prev_closing
        ledger.closing_balance = new_closing
        ledger.save()
