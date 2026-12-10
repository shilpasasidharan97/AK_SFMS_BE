from django.contrib import admin
from unfold.admin import ModelAdmin
from .models import StaffProfile, AttendanceRecord, AdvanceLoan, SalarySlip, SalaryPayment

# Designation is registered under 'System Defaults & Config' (defaults.admin.DesignationAdmin)

@admin.register(StaffProfile)
class StaffProfileAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('name', 'phone', 'designation', 'join_date', 'hourly_rate', 'full_day_hours', 'half_day_hours', 'is_active')
    list_filter = ('designation', 'is_active')
    search_fields = ('name', 'phone', 'designation__name')

@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('date', 'staff', 'status', 'hours_worked', 'approval_status', 'submitted_by', 'reviewed_by')
    list_filter = ('date', 'status', 'approval_status')
    search_fields = ('staff__name',)

@admin.register(AdvanceLoan)
class AdvanceLoanAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('date', 'staff', 'amount', 'payment_mode', 'monthly_deduction', 'total_repaid', 'remaining_balance', 'is_deducted')
    list_filter = ('date', 'payment_mode', 'is_deducted')
    search_fields = ('staff__name', 'reason')

@admin.register(SalarySlip)
class SalarySlipAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('month', 'staff', 'hourly_rate_snapshot', 'total_hours', 'gross', 'net', 'amount_paid', 'is_paid', 'payment_date', 'payment_mode')
    list_filter = ('month', 'is_paid', 'payment_mode')
    search_fields = ('staff__name',)

@admin.register(SalaryPayment)
class SalaryPaymentAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('salary_slip', 'amount', 'payment_mode', 'payment_date', 'created_by')
    list_filter = ('payment_mode', 'payment_date')
    search_fields = ('salary_slip__staff__name', 'notes')
