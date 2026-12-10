import os
from decimal import Decimal
from django.conf import settings
from django.utils import timezone
from rest_framework import serializers
from .models import (
    DailyBilling, DailyBillingAuditLog, Purchase, ExpenseCategory, Expense,
    CashLedger, BalanceAdjustment, AuditLog, Notification, NotificationReceipt,
)
from .billing_services import compute_billing_day_summary
from users.serializers import UserSerializer

ALLOWED_RECEIPT_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.pdf'}


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ['id', 'user', 'user_name', 'user_role', 'action', 'model_name', 'object_id', 'timestamp']
        read_only_fields = fields


class DailyBillingAuditLogSerializer(serializers.ModelSerializer):
    changed_by_name = serializers.SerializerMethodField()
    changed_by_role = serializers.SerializerMethodField()

    class Meta:
        model = DailyBillingAuditLog
        fields = [
            'id',
            'billing_date',
            'action',
            'changed_by',
            'changed_by_name',
            'changed_by_role',
            'timestamp',
            'changes',
            'reason',
        ]
        read_only_fields = fields

    def get_changed_by_name(self, obj):
        if not obj.changed_by:
            return 'System'
        return obj.changed_by.name or obj.changed_by.username

    def get_changed_by_role(self, obj):
        return obj.changed_by.role if obj.changed_by else ''


class DailyBillingSerializer(serializers.ModelSerializer):
    created_by_detail = UserSerializer(source='created_by', read_only=True)
    grand_total = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    cash_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    gpay_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    credit_amount = serializers.SerializerMethodField()
    due_collection = serializers.SerializerMethodField()
    due_collection_cash = serializers.SerializerMethodField()
    due_collection_digital = serializers.SerializerMethodField()
    expenses_total = serializers.SerializerMethodField()
    expense_breakdown = serializers.SerializerMethodField()
    closing_cash = serializers.SerializerMethodField()
    audit_count = serializers.SerializerMethodField()

    class Meta:
        model = DailyBilling
        fields = [
            'date',
            'opening_balance',
            'total_bills',
            'grand_total',
            'gpay_amount',
            'credit_amount',
            'cash_amount',
            'due_collection',
            'due_collection_cash',
            'due_collection_digital',
            'expenses_total',
            'expense_breakdown',
            'after_12am_cash_sale',
            'closing_cash',
            'note',
            'audit_count',
            'created_by',
            'created_by_detail',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'credit_amount',
            'due_collection',
            'due_collection_cash',
            'due_collection_digital',
            'expenses_total',
            'expense_breakdown',
            'closing_cash',
            'audit_count',
            'created_by',
            'created_at',
            'updated_at',
        ]

    def _get_summary(self, obj):
        cache = getattr(self, '_summary_cache', None)
        if cache is None:
            cache = {}
            self._summary_cache = cache
        if obj.date not in cache:
            cache[obj.date] = compute_billing_day_summary(obj.date)
        return cache[obj.date]

    def get_credit_amount(self, obj):
        return f"{self._get_summary(obj)['credit_amount']:.2f}"

    def get_due_collection(self, obj):
        return f"{self._get_summary(obj)['due_collection']:.2f}"

    def get_due_collection_cash(self, obj):
        return f"{self._get_summary(obj)['due_collection_cash']:.2f}"

    def get_due_collection_digital(self, obj):
        return f"{self._get_summary(obj)['due_collection_digital']:.2f}"

    def get_expenses_total(self, obj):
        return f"{self._get_summary(obj)['expenses_total']:.2f}"

    def get_expense_breakdown(self, obj):
        return self._get_summary(obj)['expense_breakdown']

    def get_closing_cash(self, obj):
        summary = self._get_summary(obj)
        live_cash = max(
            Decimal('0.00'),
            Decimal(str(obj.grand_total or 0))
            - Decimal(str(obj.gpay_amount or 0))
            - summary['credit_amount'],
        )
        closing = (
            Decimal(str(obj.opening_balance or 0))
            + live_cash
            + summary['due_collection_cash']
            + Decimal(str(obj.after_12am_cash_sale or 0))
            - summary['expenses_total']
        )
        return f"{closing:.2f}"

    def get_audit_count(self, obj):
        return DailyBillingAuditLog.objects.filter(billing_date=obj.date).count()

    def to_representation(self, instance):
        data = super().to_representation(instance)
        summary = self._get_summary(instance)
        live_cash = max(
            Decimal('0.00'),
            Decimal(str(instance.grand_total or 0))
            - Decimal(str(instance.gpay_amount or 0))
            - summary['credit_amount'],
        )
        data['cash_amount'] = f"{live_cash:.2f}"
        return data

    def validate_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Billing date cannot be in the future.")
        return value

    def validate_total_bills(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Number of bills cannot be negative.")
        return value

    def validate_opening_balance(self, value):
        if value is not None and Decimal(str(value)) < Decimal('0.00'):
            raise serializers.ValidationError("Opening balance cannot be negative.")
        return value

    def validate_gpay_amount(self, value):
        if value is not None and Decimal(str(value)) < Decimal('0.00'):
            raise serializers.ValidationError("GPay amount cannot be negative.")
        return value

    def validate_grand_total(self, value):
        if value is not None and Decimal(str(value)) < Decimal('0.00'):
            raise serializers.ValidationError("Total sale amount cannot be negative.")
        return value

    def validate_after_12am_cash_sale(self, value):
        if value is not None and Decimal(str(value)) < Decimal('0.00'):
            raise serializers.ValidationError("After 12 AM cash sale cannot be negative.")
        return value

    def validate(self, attrs):
        billing_date = attrs.get('date') or (self.instance.date if self.instance else None)
        if billing_date is None:
            raise serializers.ValidationError({"date": "Billing date is required."})

        summary = compute_billing_day_summary(billing_date)
        credit_amt = summary['credit_amount']

        has_total = 'grand_total' in attrs and attrs['grand_total'] is not None
        has_gpay = 'gpay_amount' in attrs and attrs['gpay_amount'] is not None
        has_cash = 'cash_amount' in attrs and attrs['cash_amount'] is not None

        if has_total:
            grand_total = Decimal(str(attrs['grand_total']))
            gpay_val = Decimal(
                str(attrs['gpay_amount']) if has_gpay else (self.instance.gpay_amount if self.instance else '0.00')
            )
            if gpay_val + credit_amt > grand_total:
                raise serializers.ValidationError(
                    {
                        "grand_total": (
                            f"Total Sale Amount (₹{grand_total:.2f}) cannot be less than "
                            f"GPay (₹{gpay_val:.2f}) + Credit Amount (₹{credit_amt:.2f})."
                        )
                    }
                )
            cash_val = grand_total - gpay_val - credit_amt
        elif has_cash and has_gpay:
            # Legacy compatibility: cash + gpay without grand_total
            cash_val = Decimal(str(attrs['cash_amount']))
            gpay_val = Decimal(str(attrs['gpay_amount']))
            if cash_val < Decimal('0.00'):
                raise serializers.ValidationError({"cash_amount": "Cash amount cannot be negative."})
            grand_total = cash_val + gpay_val + credit_amt
        elif self.instance is not None:
            grand_total = Decimal(str(self.instance.grand_total or 0))
            gpay_val = Decimal(str(attrs['gpay_amount'])) if has_gpay else Decimal(str(self.instance.gpay_amount or 0))
            if gpay_val + credit_amt > grand_total:
                raise serializers.ValidationError(
                    {
                        "gpay_amount": (
                            f"GPay (₹{gpay_val:.2f}) + Credit Amount (₹{credit_amt:.2f}) "
                            f"cannot exceed Total Sale Amount (₹{grand_total:.2f})."
                        )
                    }
                )
            cash_val = grand_total - gpay_val - credit_amt
        else:
            raise serializers.ValidationError({"grand_total": "Total sale amount is required."})

        attrs['grand_total'] = grand_total
        attrs['gpay_amount'] = gpay_val
        attrs['cash_amount'] = cash_val
        attrs['credit_amount'] = credit_amt
        attrs['due_collection'] = summary['due_collection']
        attrs['expenses_total'] = summary['expenses_total']
        return attrs


class PurchaseSerializer(serializers.ModelSerializer):
    created_by_detail = UserSerializer(source='created_by', read_only=True)
    vendor_name = serializers.CharField(source='vendor.name', read_only=True)
    remaining_amount = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    initial_paid_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
        allow_null=True,
        write_only=True,
    )
    add_to_expense = serializers.BooleanField(
        required=False,
        default=False,
    )

    class Meta:
        model = Purchase
        fields = [
            'id',
            'date',
            'type',
            'vendor',
            'vendor_name',
            'supplier_name',
            'purchased_from',
            'description',
            'amount',
            'amount_paid',
            'remaining_amount',
            'payment_status',
            'payment_mode',
            'initial_paid_amount',
            'add_to_expense',
            'note',
            'created_by',
            'created_by_detail',
        ]
        read_only_fields = ['id', 'amount_paid', 'remaining_amount', 'payment_status', 'created_by']

    def get_remaining_amount(self, obj):
        return f"{obj.remaining_amount:.2f}"

    def get_payment_status(self, obj):
        amount = Decimal(str(obj.amount or 0))
        paid = Decimal(str(obj.amount_paid or 0))
        if amount > Decimal('0.00') and paid >= amount:
            return 'PAID'
        if paid > Decimal('0.00'):
            return 'PARTIAL'
        return 'CREDIT'

    def validate_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Purchase date cannot be in the future.")
        return value

    def validate_description(self, value):
        cleaned = (value or '').strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError("Description must be at least 2 characters.")
        return cleaned

    def validate_amount(self, value):
        if value is None or Decimal(str(value)) <= Decimal('0.00'):
            raise serializers.ValidationError("Purchase amount must be greater than 0.")
        return value

    def validate(self, attrs):
        purchase_type = attrs.get('type', self.instance.type if self.instance else 'Supplier')
        amount = Decimal(str(attrs.get('amount', self.instance.amount if self.instance else '0.00')))
        vendor = attrs.get('vendor', self.instance.vendor if self.instance else None)
        supplier_name = (attrs.get('supplier_name', self.instance.supplier_name if self.instance else '') or '').strip()
        purchased_from = (attrs.get('purchased_from', self.instance.purchased_from if self.instance else '') or '').strip()
        payment_mode = attrs.get('payment_mode', self.instance.payment_mode if self.instance else 'GPAY')
        initial_paid = attrs.get('initial_paid_amount', None)

        if purchase_type == 'Supplier' and not vendor and len(supplier_name) < 2:
            raise serializers.ValidationError({"vendor": "Please select a vendor for supplier purchases."})
        if purchase_type == 'Shop' and len(purchased_from) < 2:
            raise serializers.ValidationError({"purchased_from": "Purchased from source must be at least 2 characters."})

        if initial_paid is not None:
            initial_paid_dec = Decimal(str(initial_paid))
            if initial_paid_dec < Decimal('0.00'):
                raise serializers.ValidationError({"initial_paid_amount": "Paid amount cannot be negative."})
            if initial_paid_dec > amount:
                raise serializers.ValidationError({"initial_paid_amount": "Paid amount cannot exceed purchase total."})
            if vendor and initial_paid_dec > Decimal('0.00') and payment_mode not in ('CASH', 'GPAY', 'BANK_TRANSFER'):
                raise serializers.ValidationError({"payment_mode": "Select Cash, GPay, or Bank Payout when recording an upfront payment."})
        elif vendor and payment_mode not in ('CASH', 'GPAY', 'BANK_TRANSFER', 'CREDIT'):
            raise serializers.ValidationError({"payment_mode": "Invalid payment mode."})

        return attrs


class ExpenseCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpenseCategory
        fields = ['id', 'name', 'system_code', 'is_fixed', 'fixed_amount', 'is_system', 'show_in_quick_expense']
        read_only_fields = ['id', 'system_code', 'is_system', 'show_in_quick_expense']


class ExpenseSerializer(serializers.ModelSerializer):
    created_by_detail = UserSerializer(source='created_by', read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True)
    category_system_code = serializers.CharField(source='category.system_code', read_only=True)

    class Meta:
        model = Expense
        fields = [
            'id', 'date', 'category', 'category_name', 'category_system_code',
            'vendor_payment', 'purchase', 'paid_to', 'description', 'amount',
            'receipt', 'note', 'created_by', 'created_by_detail'
        ]
        read_only_fields = ['id', 'vendor_payment', 'purchase', 'created_by']

    def validate_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Expense date cannot be in the future.")
        return value

    def validate_receipt(self, value):
        if not value:
            return value
        max_mb = getattr(settings, 'MAX_RECEIPT_UPLOAD_MB', 5)
        if value.size > max_mb * 1024 * 1024:
            raise serializers.ValidationError(f"Receipt file size must be {max_mb} MB or less.")
        ext = os.path.splitext(getattr(value, 'name', '') or '')[1].lower()
        if ext not in ALLOWED_RECEIPT_EXTENSIONS:
            raise serializers.ValidationError("Only JPG, PNG, WEBP, or PDF receipt files are allowed.")
        return value

    def validate_amount(self, value):
        if value is None or Decimal(str(value)) <= Decimal('0.00'):
            raise serializers.ValidationError("Expense amount must be greater than 0.")
        return value

    def validate_paid_to(self, value):
        cleaned = (value or '').strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError("Paid to must be at least 2 characters.")
        return cleaned


class CashLedgerSerializer(serializers.ModelSerializer):
    class Meta:
        model = CashLedger
        fields = '__all__'
        read_only_fields = ['date', 'opening_balance', 'billing_total', 'customer_receipts_total', 'purchase_total', 'expense_total', 'salary_total', 'adjustments_total', 'closing_balance']


class BalanceAdjustmentSerializer(serializers.ModelSerializer):
    created_by_detail = UserSerializer(source='created_by', read_only=True)

    class Meta:
        model = BalanceAdjustment
        fields = ['id', 'date', 'amount', 'reason', 'created_by', 'created_by_detail']
        read_only_fields = ['id', 'created_by']


class NotificationReceiptSerializer(serializers.ModelSerializer):
    notification_id = serializers.UUIDField(source='notification.id', read_only=True)
    actor_id = serializers.UUIDField(source='notification.actor_id', read_only=True)
    actor_name = serializers.CharField(source='notification.actor_name', read_only=True)
    actor_role = serializers.CharField(source='notification.actor_role', read_only=True)
    actor_designation = serializers.CharField(source='notification.actor_designation', read_only=True)
    action_type = serializers.CharField(source='notification.action_type', read_only=True)
    module = serializers.CharField(source='notification.module', read_only=True)
    title = serializers.CharField(source='notification.title', read_only=True)
    message = serializers.CharField(source='notification.message', read_only=True)
    details = serializers.JSONField(source='notification.details', read_only=True)
    object_id = serializers.CharField(source='notification.object_id', read_only=True)
    created_at = serializers.DateTimeField(source='notification.created_at', read_only=True)

    class Meta:
        model = NotificationReceipt
        fields = [
            'id',
            'notification_id',
            'actor_id',
            'actor_name',
            'actor_role',
            'actor_designation',
            'action_type',
            'module',
            'title',
            'message',
            'details',
            'object_id',
            'created_at',
            'is_read',
            'read_at',
        ]
        read_only_fields = fields
