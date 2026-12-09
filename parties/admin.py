from django.contrib import admin
from .models import Vendor, VendorPayment, Customer, CustomerSale, CustomerPayment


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


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'is_active', 'total_purchased', 'total_paid', 'remaining_balance')
    list_filter = ('is_active',)
    search_fields = ('name', 'phone', 'address')


@admin.register(CustomerSale)
class CustomerSaleAdmin(admin.ModelAdmin):
    list_display = ('date', 'customer', 'total_amount', 'amount_paid', 'payment_mode', 'created_by')
    list_filter = ('date', 'payment_mode', 'customer')
    search_fields = ('customer__name', 'description', 'notes')


@admin.register(CustomerPayment)
class CustomerPaymentAdmin(admin.ModelAdmin):
    list_display = ('date', 'customer', 'amount', 'payment_mode', 'include_in_ledger', 'sale', 'created_by')
    list_filter = ('date', 'payment_mode', 'include_in_ledger', 'customer')
    search_fields = ('customer__name', 'notes')
