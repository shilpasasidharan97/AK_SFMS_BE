from django.contrib import admin
from .models import StaffProfile, AttendanceRecord, AdvanceLoan, SalarySlip

@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'designation', 'join_date', 'base_salary', 'is_active')
    list_filter = ('designation', 'is_active')
    search_fields = ('name', 'phone')

@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ('date', 'staff', 'status', 'leave_type', 'is_locked')
    list_filter = ('date', 'status', 'is_locked')
    search_fields = ('staff__name',)

@admin.register(AdvanceLoan)
class AdvanceLoanAdmin(admin.ModelAdmin):
    list_display = ('date', 'staff', 'amount', 'monthly_deduction', 'total_repaid', 'remaining_balance', 'is_deducted')
    list_filter = ('date', 'is_deducted')
    search_fields = ('staff__name', 'reason')

@admin.register(SalarySlip)
class SalarySlipAdmin(admin.ModelAdmin):
    list_display = ('month', 'staff', 'gross', 'advance_deduction', 'other_deduction', 'net', 'is_paid', 'payment_date', 'payment_mode')
    list_filter = ('month', 'is_paid', 'payment_mode')
    search_fields = ('staff__name',)
