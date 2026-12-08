from rest_framework import serializers
from .models import StaffProfile, AttendanceRecord, AdvanceLoan, SalarySlip

class StaffProfileSerializer(serializers.ModelSerializer):
    user_username = serializers.CharField(source='user.username', read_only=True)

    class Meta:
        model = StaffProfile
        fields = ['id', 'name', 'phone', 'designation', 'join_date', 'base_salary', 'is_active', 'user', 'user_username', 'created_at', 'updated_at']
        read_only_fields = ['id', 'user', 'user_username', 'created_at', 'updated_at']


class AttendanceRecordSerializer(serializers.ModelSerializer):
    staff_id = serializers.PrimaryKeyRelatedField(queryset=StaffProfile.objects.all(), source='staff')

    class Meta:
        model = AttendanceRecord
        fields = ['id', 'date', 'staff_id', 'status', 'leave_type', 'is_locked']
        read_only_fields = ['id']


class AdvanceLoanSerializer(serializers.ModelSerializer):
    staff_id = serializers.PrimaryKeyRelatedField(queryset=StaffProfile.objects.all(), source='staff')
    given_on = serializers.DateField(source='date')

    class Meta:
        model = AdvanceLoan
        fields = ['id', 'staff_id', 'given_on', 'amount', 'reason', 'monthly_deduction', 'total_repaid', 'remaining_balance', 'is_deducted']
        read_only_fields = ['id', 'total_repaid', 'remaining_balance', 'is_deducted']


class SalarySlipSerializer(serializers.ModelSerializer):
    staff_id = serializers.PrimaryKeyRelatedField(queryset=StaffProfile.objects.all(), source='staff')
    paid_on = serializers.DateTimeField(source='payment_date', required=False, allow_null=True)
    mode = serializers.CharField(source='payment_mode', required=False, allow_blank=True)

    class Meta:
        model = SalarySlip
        fields = ['id', 'staff_id', 'month', 'working_days', 'present_days', 'gross', 'advance_deduction', 'other_deduction', 'net', 'is_paid', 'paid_on', 'mode', 'notes']
        read_only_fields = ['id']
