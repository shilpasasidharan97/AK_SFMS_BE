from datetime import date
from decimal import Decimal
from rest_framework import serializers
from .models import DailyBilling, Purchase, ExpenseCategory, Expense, CashLedger, BalanceAdjustment
from users.serializers import UserSerializer

class DailyBillingSerializer(serializers.ModelSerializer):
    created_by_detail = UserSerializer(source='created_by', read_only=True)
    grand_total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = DailyBilling
        fields = ['date', 'total_bills', 'cash_amount', 'gpay_amount', 'grand_total', 'note', 'created_by', 'created_by_detail']
        read_only_fields = ['created_by']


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
        if value > date.today():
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
        fields = ['id', 'name', 'is_fixed', 'fixed_amount', 'is_system', 'show_in_quick_expense']
        read_only_fields = ['id', 'is_system', 'show_in_quick_expense']


class ExpenseSerializer(serializers.ModelSerializer):
    created_by_detail = UserSerializer(source='created_by', read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True)

    class Meta:
        model = Expense
        fields = ['id', 'date', 'category', 'category_name', 'vendor_payment', 'purchase', 'paid_to', 'description', 'amount', 'receipt', 'note', 'created_by', 'created_by_detail']
        read_only_fields = ['id', 'vendor_payment', 'purchase', 'created_by']

    def validate_date(self, value):
        if value > date.today():
            raise serializers.ValidationError("Expense date cannot be in the future.")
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
