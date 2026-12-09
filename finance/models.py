import uuid
from decimal import Decimal
from django.db import models
from django.conf import settings

class DailyBilling(models.Model):
    # Use date as primary key as requested (unique daily entry)
    date = models.DateField(primary_key=True, db_index=True)
    total_bills = models.IntegerField(default=0)
    cash_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    gpay_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    grand_total = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    note = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='billing_entries')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        self.grand_total = self.cash_amount + self.gpay_amount
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Billing {self.date} - Total: ₹{self.grand_total}"


class Purchase(models.Model):
    TYPE_CHOICES = (
        ('Supplier', 'Supplier'),
        ('Shop', 'Shop'),
    )
    PAYMENT_MODE_CHOICES = (
        ('CASH', 'Cash'),
        ('GPAY', 'GPay/UPI'),
        ('BANK_TRANSFER', 'Bank Payout'),
        ('CREDIT', 'Credit'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField(db_index=True)
    type = models.CharField(max_length=15, choices=TYPE_CHOICES, default='Supplier')
    vendor = models.ForeignKey(
        'parties.Vendor',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='purchases'
    )
    supplier_name = models.CharField(max_length=200, blank=True)
    purchased_from = models.CharField(max_length=200, blank=True)
    description = models.TextField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    payment_mode = models.CharField(max_length=15, choices=PAYMENT_MODE_CHOICES, default='GPAY')
    add_to_expense = models.BooleanField(default=False)
    note = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='purchases')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def remaining_amount(self):
        rem = Decimal(str(self.amount or 0)) - Decimal(str(self.amount_paid or 0))
        return max(Decimal('0.00'), rem)

    def __str__(self):
        vendor_label = self.vendor.name if self.vendor_id else (self.supplier_name if self.type == 'Supplier' else self.purchased_from)
        return f"Purchase {self.date} ({self.type}) - {vendor_label}: ₹{self.amount}"


class ExpenseCategory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    is_fixed = models.BooleanField(default=False)
    fixed_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    is_system = models.BooleanField(
        default=False,
        help_text="System-locked categories cannot be deleted from the shop UI."
    )
    show_in_quick_expense = models.BooleanField(
        default=True,
        help_text="Show this category in the Dashboard Quick Expense dropdown."
    )

    def __str__(self):
        return f"{self.name} ({'Fixed' if self.is_fixed else 'Variable'})"


class Expense(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField(db_index=True)
    category = models.ForeignKey(ExpenseCategory, on_delete=models.CASCADE, related_name='expenses')
    vendor_payment = models.OneToOneField(
        'parties.VendorPayment',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='expense_entry',
    )
    purchase = models.OneToOneField(
        'finance.Purchase',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='expense_entry',
    )
    paid_to = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    receipt = models.FileField(upload_to='receipts/', blank=True, null=True)
    note = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='expenses')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Expense {self.date} - {self.category.name} ({self.paid_to}): ₹{self.amount}"


class CashLedger(models.Model):
    date = models.DateField(primary_key=True, db_index=True)
    opening_balance = models.DecimalField(max_digits=15, decimal_places=2, default=0.00)
    billing_total = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    customer_receipts_total = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    purchase_total = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    expense_total = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    salary_total = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    adjustments_total = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    closing_balance = models.DecimalField(max_digits=15, decimal_places=2, default=0.00)

    def __str__(self):
        return f"Ledger {self.date} - Open: ₹{self.opening_balance} | Close: ₹{self.closing_balance}"


class BalanceAdjustment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField(db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)  # positive = deposit, negative = withdrawal
    reason = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='adjustments')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        action = "Deposit" if self.amount > 0 else "Withdrawal"
        return f"Adjustment {self.date} ({action}): ₹{abs(self.amount)}"
