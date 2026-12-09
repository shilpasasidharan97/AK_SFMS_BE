from django.contrib import admin
from .models import StaffProfile, AttendanceRecord, AdvanceLoan, SalarySlip

# Designation is registered under 'System Defaults & Config' (defaults.admin.DesignationAdmin)

@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'designation', 'join_date', 'hourly_rate', 'full_day_hours', 'half_day_hours', 'is_active')
    list_filter = ('designation', 'is_active')
    search_fields = ('name', 'phone', 'designation__name')

@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ('date', 'staff', 'status', 'hours_worked', 'approval_status', 'submitted_by', 'reviewed_by')
    list_filter = ('date', 'status', 'approval_status')
    search_fields = ('staff__name',)

@admin.register(AdvanceLoan)
class AdvanceLoanAdmin(admin.ModelAdmin):
    list_display = ('date', 'staff', 'amount', 'monthly_deduction', 'total_repaid', 'remaining_balance', 'is_deducted')
    list_filter = ('date', 'is_deducted')
    search_fields = ('staff__name', 'reason')

@admin.register(SalarySlip)
class SalarySlipAdmin(admin.ModelAdmin):
    list_display = ('month', 'staff', 'hourly_rate_snapshot', 'total_hours', 'gross', 'advance_deduction', 'other_deduction', 'net', 'is_paid', 'payment_date', 'payment_mode')
    list_filter = ('month', 'is_paid', 'payment_mode')
    search_fields = ('staff__name',)
