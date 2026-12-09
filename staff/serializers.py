import re
from decimal import Decimal
from django.utils import timezone
from rest_framework import serializers
from defaults.models import Designation
from .models import StaffProfile, AttendanceRecord, AdvanceLoan, SalarySlip, SalaryPayment

PHONE_REGEX = re.compile(r'^[6-9]\d{9}$')


def normalize_indian_phone(raw_value):
    cleaned = re.sub(r'[\s\-()+]+', '', str(raw_value or ''))
    if len(cleaned) == 12 and cleaned.startswith('91'):
        cleaned = cleaned[2:]
    elif len(cleaned) == 11 and cleaned.startswith('0'):
        cleaned = cleaned[1:]
    return cleaned


class StaffProfileSerializer(serializers.ModelSerializer):
    user_username = serializers.CharField(source='user.username', read_only=True)
    designation = serializers.SlugRelatedField(
        slug_field='name',
        queryset=Designation.objects.all()
    )
    designation_id = serializers.UUIDField(source='designation.id', read_only=True)

    class Meta:
        model = StaffProfile
        fields = [
            'id', 'name', 'phone', 'designation', 'designation_id', 'join_date',
            'hourly_rate', 'full_day_hours', 'half_day_hours',
            'is_active', 'user', 'user_username', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'designation_id', 'user', 'user_username', 'created_at', 'updated_at']

    def validate_name(self, value):
        cleaned = (value or '').strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError("Staff name must be at least 2 characters.")
        if not re.search(r'[A-Za-z]', cleaned):
            raise serializers.ValidationError("Staff name must include letters.")
        return cleaned

    def validate_phone(self, value):
        cleaned = normalize_indian_phone(value)
        if not PHONE_REGEX.match(cleaned):
            raise serializers.ValidationError("Enter a valid 10-digit mobile number starting with 6–9.")
        qs = StaffProfile.objects.filter(phone=cleaned)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A staff member with this phone number already exists.")
        return cleaned

    def validate_join_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Join date cannot be in the future.")
        return value

    def validate_hourly_rate(self, value):
        if value <= Decimal('0.00'):
            raise serializers.ValidationError("Hourly rate must be greater than 0.")
        return value

    def validate(self, attrs):
        full_hrs = attrs.get('full_day_hours', getattr(self.instance, 'full_day_hours', Decimal('12.00')))
        half_hrs = attrs.get('half_day_hours', getattr(self.instance, 'half_day_hours', Decimal('6.00')))
        if full_hrs <= Decimal('0.00') or full_hrs > Decimal('24.00'):
            raise serializers.ValidationError({"full_day_hours": "Full day hours must be between 0 and 24."})
        if half_hrs <= Decimal('0.00') or half_hrs > full_hrs:
            raise serializers.ValidationError({"half_day_hours": "Half day hours must be > 0 and <= full day hours."})
        return attrs


class AttendanceRecordSerializer(serializers.ModelSerializer):
    staff_id = serializers.PrimaryKeyRelatedField(queryset=StaffProfile.objects.all(), source='staff')
    staff_name = serializers.CharField(source='staff.name', read_only=True)
    submitted_by_name = serializers.CharField(source='submitted_by.name', read_only=True, default='')
    reviewed_by_name = serializers.CharField(source='reviewed_by.name', read_only=True, default='')

    class Meta:
        model = AttendanceRecord
        fields = [
            'id', 'date', 'staff_id', 'staff_name', 'status', 'hours_worked',
            'leave_type', 'is_locked', 'approval_status', 'pending_status',
            'pending_hours_worked', 'submitted_by', 'submitted_by_name',
            'reviewed_by', 'reviewed_by_name', 'reviewed_at'
        ]
        read_only_fields = ['id', 'approval_status', 'pending_status', 'pending_hours_worked', 'submitted_by', 'reviewed_by', 'reviewed_at']

    def validate_hours_worked(self, value):
        if value < Decimal('0.00') or value > Decimal('24.00'):
            raise serializers.ValidationError("Hours worked must be between 0 and 24.")
        return value


class AdvanceLoanSerializer(serializers.ModelSerializer):
    staff_id = serializers.PrimaryKeyRelatedField(queryset=StaffProfile.objects.all(), source='staff')
    given_on = serializers.DateField(source='date')

    class Meta:
        model = AdvanceLoan
        fields = ['id', 'staff_id', 'given_on', 'amount', 'payment_mode', 'reason', 'monthly_deduction', 'total_repaid', 'remaining_balance', 'is_deducted']
        read_only_fields = ['id', 'total_repaid', 'remaining_balance', 'is_deducted']


class SalaryPaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = SalaryPayment
        fields = ['id', 'amount', 'payment_date', 'payment_mode', 'notes']
        read_only_fields = ['id', 'payment_date']


class SalarySlipSerializer(serializers.ModelSerializer):
    staff_id = serializers.PrimaryKeyRelatedField(queryset=StaffProfile.objects.all(), source='staff')
    paid_on = serializers.DateTimeField(source='payment_date', required=False, allow_null=True)
    mode = serializers.CharField(source='payment_mode', required=False, allow_blank=True)
    remaining_amount = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    payments = SalaryPaymentSerializer(many=True, read_only=True)

    class Meta:
        model = SalarySlip
        fields = [
            'id', 'staff_id', 'month', 'working_days', 'present_days',
            'hourly_rate_snapshot', 'total_hours', 'gross',
            'advance_deduction', 'other_deduction', 'net',
            'amount_paid', 'remaining_amount', 'payment_status',
            'is_paid', 'paid_on', 'mode', 'notes', 'payments'
        ]
        read_only_fields = ['id', 'amount_paid', 'remaining_amount', 'payment_status', 'payments']

    def get_remaining_amount(self, obj):
        return f"{obj.remaining_amount:.2f}"

    def get_payment_status(self, obj):
        if obj.is_paid:
            return 'PAID'
        if Decimal(str(obj.amount_paid or 0)) > Decimal('0.00'):
            return 'PARTIAL'
        return 'PENDING'
