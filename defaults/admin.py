from django.contrib import admin
from .models import Designation, DefaultExpenseCategory


@admin.register(Designation)
class DesignationAdmin(admin.ModelAdmin):
    list_display = ('name', 'default_role', 'is_active', 'created_at')
    list_filter = ('default_role', 'is_active')
    list_editable = ('default_role', 'is_active')
    search_fields = ('name',)


@admin.register(DefaultExpenseCategory)
class DefaultExpenseCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_fixed', 'fixed_amount', 'is_system', 'show_in_quick_expense')
    list_filter = ('is_fixed', 'is_system', 'show_in_quick_expense')
    list_editable = ('is_fixed', 'fixed_amount', 'is_system', 'show_in_quick_expense')
    search_fields = ('name',)
