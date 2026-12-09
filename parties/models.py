import uuid
from decimal import Decimal
from django.db import models
from django.db.models import Sum
from django.conf import settings


class Vendor(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=15, db_index=True)
    company_name = models.CharField(max_length=200, blank=True)
    vendor_type = models.ForeignKey(
        'defaults.VendorType',
        on_delete=models.PROTECT,
        related_name='vendors',
    )
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    @property
    def total_purchased(self):
        val = self.purchases.aggregate(total=Sum('amount'))['total']
        return val if val is not None else Decimal('0.00')

    @property
    def total_paid(self):
        val = self.payments.aggregate(total=Sum('amount'))['total']
        return val if val is not None else Decimal('0.00')

    @property
    def remaining_balance(self):
        rem = self.total_purchased - self.total_paid
        return max(Decimal('0.00'), rem)

    def __str__(self):
        type_label = self.vendor_type.name if self.vendor_type_id else 'Unassigned'
        return f"{self.name} ({type_label}) - Due: ₹{self.remaining_balance}"


class VendorPayment(models.Model):
    PAYMENT_MODE_CHOICES = (
        ('CASH', 'Cash Drawer'),
        ('GPAY', 'GPay / UPI'),
        ('BANK_TRANSFER', 'Bank Payout'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT, related_name='payments')
    purchase = models.ForeignKey(
        'finance.Purchase',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='vendor_payments'
    )
    date = models.DateField(db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_mode = models.CharField(max_length=20, choices=PAYMENT_MODE_CHOICES)
    add_to_expense = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='vendor_payments'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f"VendorPayment {self.date} - {self.vendor.name}: ₹{self.amount} ({self.payment_mode})"


class Customer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=15, db_index=True)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    @property
    def total_purchased(self):
        val = self.sales.aggregate(total=Sum('total_amount'))['total']
        return val if val is not None else Decimal('0.00')

    @property
    def total_paid(self):
        val = self.payments.aggregate(total=Sum('amount'))['total']
        return val if val is not None else Decimal('0.00')

    @property
    def remaining_balance(self):
        rem = self.total_purchased - self.total_paid
        return max(Decimal('0.00'), rem)

    def __str__(self):
        return f"{self.name} ({self.phone}) - Due: ₹{self.remaining_balance}"


class CustomerSale(models.Model):
    PAYMENT_MODE_CHOICES = (
        ('CASH', 'Cash'),
        ('GPAY', 'GPay/UPI'),
        ('BANK_TRANSFER', 'Bank Transfer'),
        ('CREDIT', 'Credit'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='sales')
    date = models.DateField(db_index=True)
    description = models.TextField()
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    payment_mode = models.CharField(max_length=20, choices=PAYMENT_MODE_CHOICES, default='CREDIT')
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='customer_sales',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', '-created_at']

    @property
    def remaining_amount(self):
        rem = Decimal(str(self.total_amount or 0)) - Decimal(str(self.amount_paid or 0))
        return max(Decimal('0.00'), rem)

    def __str__(self):
        return f"CustomerSale {self.date} - {self.customer.name}: ₹{self.total_amount}"


class CustomerPayment(models.Model):
    PAYMENT_MODE_CHOICES = (
        ('CASH', 'Cash Drawer'),
        ('GPAY', 'GPay / UPI'),
        ('BANK_TRANSFER', 'Bank Transfer'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='payments')
    sale = models.ForeignKey(
        CustomerSale,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='customer_payments',
    )
    date = models.DateField(db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_mode = models.CharField(max_length=20, choices=PAYMENT_MODE_CHOICES)
    include_in_ledger = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='customer_payments',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f"CustomerPayment {self.date} - {self.customer.name}: ₹{self.amount} ({self.payment_mode})"
