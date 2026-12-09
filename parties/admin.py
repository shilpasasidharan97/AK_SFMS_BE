from django.contrib import admin
from .models import Vendor, VendorPayment


@admin.register(Vendor)
class VendorAdmin(admin.ModelAdmin):
    list_display = ('name', 'company_name', 'vendor_type', 'phone', 'is_active', 'total_purchased', 'total_paid', 'remaining_balance')
    list_filter = ('vendor_type', 'is_active')
    search_fields = ('name', 'company_name', 'phone')


@admin.register(VendorPayment)
class VendorPaymentAdmin(admin.ModelAdmin):
    list_display = ('date', 'vendor', 'amount', 'payment_mode', 'add_to_expense', 'purchase', 'created_by')
    list_filter = ('date', 'payment_mode', 'add_to_expense', 'vendor')
    search_fields = ('vendor__name', 'notes')
