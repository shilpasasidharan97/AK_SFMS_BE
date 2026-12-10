from django.contrib import admin
from unfold.admin import ModelAdmin
from .models import Designation, DefaultExpenseCategory, VendorType


@admin.register(Designation)
class DesignationAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('name', 'default_role', 'is_active', 'created_at')
    list_filter = ('default_role', 'is_active')
    list_editable = ('default_role', 'is_active')
    search_fields = ('name',)


@admin.register(DefaultExpenseCategory)
class DefaultExpenseCategoryAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('name', 'system_code', 'is_fixed', 'fixed_amount', 'is_system', 'show_in_quick_expense')
    list_filter = ('is_fixed', 'is_system', 'show_in_quick_expense', 'system_code')
    list_editable = ('is_fixed', 'fixed_amount', 'is_system', 'show_in_quick_expense')
    readonly_fields = ('system_code',)
    search_fields = ('name', 'system_code')


@admin.register(VendorType)
class VendorTypeAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('name', 'is_active', 'created_at')
    list_filter = ('is_active',)
    list_editable = ('is_active',)
    search_fields = ('name',)
