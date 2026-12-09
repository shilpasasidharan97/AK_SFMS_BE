import re
from decimal import Decimal
from django.utils import timezone
from rest_framework import serializers
from users.serializers import UserSerializer
from .models import Vendor, VendorPayment, Customer, CustomerSale, CustomerPayment

PHONE_REGEX = re.compile(r'^[6-9]\d{9}$')


def normalize_indian_phone(raw_value):
    cleaned = re.sub(r'[\s\-()+]+', '', str(raw_value or ''))
    if len(cleaned) == 12 and cleaned.startswith('91'):
        cleaned = cleaned[2:]
    elif len(cleaned) == 11 and cleaned.startswith('0'):
        cleaned = cleaned[1:]
    return cleaned


class VendorSerializer(serializers.ModelSerializer):
    vendor_type_name = serializers.CharField(source='vendor_type.name', read_only=True)
    total_purchased = serializers.SerializerMethodField()
    total_paid = serializers.SerializerMethodField()
    remaining_balance = serializers.SerializerMethodField()
    purchases_count = serializers.SerializerMethodField()

    class Meta:
        model = Vendor
        fields = [
            'id',
            'name',
            'phone',
            'company_name',
            'vendor_type',
            'vendor_type_name',
            'address',
            'notes',
            'is_active',
            'total_purchased',
            'total_paid',
            'remaining_balance',
            'purchases_count',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'vendor_type_name',
            'total_purchased',
            'total_paid',
            'remaining_balance',
            'purchases_count',
            'created_at',
            'updated_at',
        ]

    def validate_name(self, value):
        cleaned = (value or '').strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError("Vendor name must be at least 2 characters.")
        if not re.search(r'[A-Za-z]', cleaned):
            raise serializers.ValidationError("Vendor name must include letters.")
        return cleaned

    def validate_phone(self, value):
        cleaned = normalize_indian_phone(value)
        if not PHONE_REGEX.match(cleaned):
            raise serializers.ValidationError("Enter a valid 10-digit mobile number starting with 6–9.")
        qs = Vendor.objects.filter(phone=cleaned)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A vendor with this phone number already exists.")
        return cleaned

    def validate_company_name(self, value):
        cleaned = (value or '').strip()
        if cleaned and len(cleaned) < 2:
            raise serializers.ValidationError("Company name must be at least 2 characters if provided.")
        return cleaned

    def validate_address(self, value):
        return (value or '').strip()

    def validate_notes(self, value):
        return (value or '').strip()

    def get_total_purchased(self, obj):
        return f"{obj.total_purchased:.2f}"

    def get_total_paid(self, obj):
        return f"{obj.total_paid:.2f}"

    def get_remaining_balance(self, obj):
        return f"{obj.remaining_balance:.2f}"

    def get_purchases_count(self, obj):
        return obj.purchases.count()


class VendorPaymentSerializer(serializers.ModelSerializer):
    vendor_name = serializers.CharField(source='vendor.name', read_only=True)
    created_by_detail = UserSerializer(source='created_by', read_only=True)
    add_to_expense = serializers.BooleanField(required=True)

    class Meta:
        model = VendorPayment
        fields = [
            'id',
            'vendor',
            'vendor_name',
            'purchase',
            'date',
            'amount',
            'payment_mode',
            'add_to_expense',
            'notes',
            'created_by',
            'created_by_detail',
            'created_at',
        ]
        read_only_fields = ['id', 'created_by', 'created_by_detail', 'created_at']

    def validate_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Payment date cannot be in the future.")
        return value

    def validate_amount(self, value):
        if value is None or Decimal(str(value)) <= Decimal('0.00'):
            raise serializers.ValidationError("Payment amount must be greater than 0.")
        return value

    def validate_payment_mode(self, value):
        allowed = {choice[0] for choice in VendorPayment.PAYMENT_MODE_CHOICES}
        if value not in allowed:
            raise serializers.ValidationError("Invalid payment mode. Choose Cash, GPay, or Bank Payout.")
        return value

    def validate(self, attrs):
        vendor = attrs.get('vendor') or (self.instance.vendor if self.instance else None)
        purchase = attrs.get('purchase', self.instance.purchase if self.instance else None)
        amount = Decimal(str(attrs.get('amount', self.instance.amount if self.instance else '0.00')))

        if vendor is None:
            raise serializers.ValidationError({"vendor": "Vendor is required."})

        existing_amount = Decimal(str(self.instance.amount)) if self.instance else Decimal('0.00')
        effective_remaining = vendor.remaining_balance + existing_amount
        if amount > effective_remaining:
            raise serializers.ValidationError(
                {"amount": f"Payment amount (₹{amount:.2f}) exceeds vendor remaining balance (₹{effective_remaining:.2f})."}
            )

        if purchase is not None:
            if purchase.vendor_id != vendor.id:
                raise serializers.ValidationError({"purchase": "Selected purchase does not belong to this vendor."})
            purchase_remaining = purchase.remaining_amount + (
                existing_amount if (self.instance and self.instance.purchase_id == purchase.id) else Decimal('0.00')
            )
            if amount > purchase_remaining:
                raise serializers.ValidationError(
                    {"amount": f"Payment amount (₹{amount:.2f}) exceeds this purchase's remaining balance (₹{purchase_remaining:.2f})."}
                )

        return attrs


class CustomerSerializer(serializers.ModelSerializer):
    total_purchased = serializers.SerializerMethodField()
    total_paid = serializers.SerializerMethodField()
    remaining_balance = serializers.SerializerMethodField()
    sales_count = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = [
            'id',
            'name',
            'phone',
            'address',
            'notes',
            'is_active',
            'total_purchased',
            'total_paid',
            'remaining_balance',
            'sales_count',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'total_purchased',
            'total_paid',
            'remaining_balance',
            'sales_count',
            'created_at',
            'updated_at',
        ]

    def validate_name(self, value):
        cleaned = (value or '').strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError("Customer name must be at least 2 characters.")
        if not re.search(r'[A-Za-z]', cleaned):
            raise serializers.ValidationError("Customer name must include letters.")
        return cleaned

    def validate_phone(self, value):
        cleaned = normalize_indian_phone(value)
        if not PHONE_REGEX.match(cleaned):
            raise serializers.ValidationError("Enter a valid 10-digit mobile number starting with 6–9.")
        qs = Customer.objects.filter(phone=cleaned)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A customer with this phone number already exists.")
        return cleaned

    def validate_address(self, value):
        return (value or '').strip()

    def validate_notes(self, value):
        return (value or '').strip()

    def get_total_purchased(self, obj):
        return f"{obj.total_purchased:.2f}"

    def get_total_paid(self, obj):
        return f"{obj.total_paid:.2f}"

    def get_remaining_balance(self, obj):
        return f"{obj.remaining_balance:.2f}"

    def get_sales_count(self, obj):
        return obj.sales.count()


class CustomerSaleSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    created_by_detail = UserSerializer(source='created_by', read_only=True)
    remaining_amount = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    initial_paid_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
        allow_null=True,
        write_only=True,
    )
    include_in_ledger = serializers.BooleanField(
        required=False,
        default=False,
        write_only=True,
    )

    class Meta:
        model = CustomerSale
        fields = [
            'id',
            'customer',
            'customer_name',
            'date',
            'description',
            'total_amount',
            'amount_paid',
            'remaining_amount',
            'payment_status',
            'payment_mode',
            'initial_paid_amount',
            'include_in_ledger',
            'notes',
            'created_by',
            'created_by_detail',
            'created_at',
        ]
        read_only_fields = [
            'id',
            'customer_name',
            'amount_paid',
            'remaining_amount',
            'payment_status',
            'created_by',
            'created_by_detail',
            'created_at',
        ]

    def get_remaining_amount(self, obj):
        return f"{obj.remaining_amount:.2f}"

    def get_payment_status(self, obj):
        total = Decimal(str(obj.total_amount or 0))
        paid = Decimal(str(obj.amount_paid or 0))
        if total > Decimal('0.00') and paid >= total:
            return 'PAID'
        if paid > Decimal('0.00'):
            return 'PARTIAL'
        return 'CREDIT'

    def validate_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Sale date cannot be in the future.")
        return value

    def validate_description(self, value):
        cleaned = (value or '').strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError("Description must be at least 2 characters.")
        return cleaned

    def validate_total_amount(self, value):
        if value is None or Decimal(str(value)) <= Decimal('0.00'):
            raise serializers.ValidationError("Sale amount must be greater than 0.")
        return value

    def validate(self, attrs):
        total = Decimal(str(attrs.get('total_amount', self.instance.total_amount if self.instance else '0.00')))
        payment_mode = attrs.get('payment_mode', self.instance.payment_mode if self.instance else 'CREDIT')
        initial_paid = attrs.get('initial_paid_amount', None)

        if initial_paid is not None:
            initial_paid_dec = Decimal(str(initial_paid))
            if initial_paid_dec < Decimal('0.00'):
                raise serializers.ValidationError({"initial_paid_amount": "Paid amount cannot be negative."})
            if initial_paid_dec > total:
                raise serializers.ValidationError({"initial_paid_amount": "Paid amount cannot exceed sale total."})
            if initial_paid_dec > Decimal('0.00') and payment_mode not in ('CASH', 'GPAY', 'BANK_TRANSFER'):
                raise serializers.ValidationError({"payment_mode": "Select Cash, GPay, or Bank Transfer when recording an upfront payment."})
        elif payment_mode not in ('CASH', 'GPAY', 'BANK_TRANSFER', 'CREDIT'):
            raise serializers.ValidationError({"payment_mode": "Invalid payment mode."})

        return attrs


class CustomerPaymentSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    created_by_detail = UserSerializer(source='created_by', read_only=True)

    class Meta:
        model = CustomerPayment
        fields = [
            'id',
            'customer',
            'customer_name',
            'sale',
            'date',
            'amount',
            'payment_mode',
            'include_in_ledger',
            'notes',
            'created_by',
            'created_by_detail',
            'created_at',
        ]
        read_only_fields = ['id', 'customer_name', 'created_by', 'created_by_detail', 'created_at']

    def validate_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Payment date cannot be in the future.")
        return value

    def validate_amount(self, value):
        if value is None or Decimal(str(value)) <= Decimal('0.00'):
            raise serializers.ValidationError("Payment amount must be greater than 0.")
        return value

    def validate_payment_mode(self, value):
        allowed = {choice[0] for choice in CustomerPayment.PAYMENT_MODE_CHOICES}
        if value not in allowed:
            raise serializers.ValidationError("Invalid payment mode. Choose Cash, GPay, or Bank Transfer.")
        return value

    def validate(self, attrs):
        customer = attrs.get('customer') or (self.instance.customer if self.instance else None)
        sale = attrs.get('sale', self.instance.sale if self.instance else None)
        amount = Decimal(str(attrs.get('amount', self.instance.amount if self.instance else '0.00')))

        if customer is None:
            raise serializers.ValidationError({"customer": "Customer is required."})

        existing_amount = Decimal(str(self.instance.amount)) if self.instance else Decimal('0.00')
        effective_remaining = customer.remaining_balance + existing_amount
        if amount > effective_remaining:
            raise serializers.ValidationError(
                {"amount": f"Payment amount (₹{amount:.2f}) exceeds customer remaining balance (₹{effective_remaining:.2f})."}
            )

        if sale is not None:
            if sale.customer_id != customer.id:
                raise serializers.ValidationError({"sale": "Selected purchase does not belong to this customer."})
            sale_remaining = sale.remaining_amount + (
                existing_amount if (self.instance and self.instance.sale_id == sale.id) else Decimal('0.00')
            )
            if amount > sale_remaining:
                raise serializers.ValidationError(
                    {"amount": f"Payment amount (₹{amount:.2f}) exceeds this bill's remaining balance (₹{sale_remaining:.2f})."}
                )

        return attrs
