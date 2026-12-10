from django.contrib import admin
from datetime import datetime
from unfold.admin import ModelAdmin
from .models import (
    DailyBilling, DailyBillingAuditLog, Purchase, ExpenseCategory, Expense,
    CashLedger, BalanceAdjustment, AuditLog, Notification, NotificationReceipt,
    DevicePushToken,
)

def parse_localized_date(date_str):
    if not date_str:
        return None
    # Strip any special quotes
    cleaned = date_str.replace('“', '').replace('”', '').replace('"', '').replace("'", "").strip()
    
    # Try ISO format first (YYYY-MM-DD)
    try:
        return datetime.strptime(cleaned, "%Y-%m-%d").date()
    except ValueError:
        pass
        
    # Try common formats that might appear in localized Django admin lists
    # E.g. "May 15, 2026", "May 15, 2026", "May. 15, 2026", "15 May 2026"
    formats = [
        "%B %d, %Y",   # May 15, 2026
        "%b %d, %Y",   # May 15, 2026 (abbreviated)
        "%b. %d, %Y",  # May. 15, 2026
        "%B %d %Y",
        "%b %d %Y",
        "%d %B %Y",
        "%d %b %Y",
        "%d-%m-%Y",
        "%m/%d/%Y",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
            
    return None

class DatePrimaryKeyAdminMixin:
    def _clean_action_checkbox_pks(self, request):
        if request.method == 'POST' and '_selected_action' in request.POST:
            pks = request.POST.getlist('_selected_action')
            cleaned_pks = []
            for pk in pks:
                parsed = parse_localized_date(pk)
                if parsed:
                    cleaned_pks.append(parsed.strftime("%Y-%m-%d"))
                else:
                    cleaned_pks.append(pk)
            # Replace the values in request.POST
            post = request.POST.copy()
            post.setlist('_selected_action', cleaned_pks)
            request.POST = post

    def changelist_view(self, request, extra_context=None):
        self._clean_action_checkbox_pks(request)
        return super().changelist_view(request, extra_context=extra_context)

    def response_action(self, request, queryset):
        self._clean_action_checkbox_pks(request)
        return super().response_action(request, queryset)

@admin.register(DailyBilling)
class DailyBillingAdmin(DatePrimaryKeyAdminMixin, ModelAdmin):
    compressed_fields = True
    list_display = ('date', 'opening_balance', 'total_bills', 'grand_total', 'gpay_amount', 'credit_amount', 'cash_amount', 'due_collection', 'expenses_total', 'after_12am_cash_sale', 'created_by')
    list_filter = ('date',)
    search_fields = ('note',)


@admin.register(DailyBillingAuditLog)
class DailyBillingAuditLogAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('billing_date', 'action', 'changed_by', 'timestamp')
    list_filter = ('action', 'billing_date')
    readonly_fields = ('id', 'billing_date', 'action', 'changed_by', 'timestamp', 'changes', 'reason')

@admin.register(Purchase)
class PurchaseAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('date', 'type', 'vendor', 'supplier_name', 'purchased_from', 'amount', 'amount_paid', 'payment_mode', 'add_to_expense', 'created_by')
    list_filter = ('date', 'type', 'payment_mode', 'add_to_expense', 'vendor')
    search_fields = ('vendor__name', 'supplier_name', 'purchased_from', 'description')

# ExpenseCategory is registered under 'System Defaults & Config' (defaults.admin.DefaultExpenseCategoryAdmin)

@admin.register(Expense)
class ExpenseAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('date', 'category', 'paid_to', 'amount', 'created_by')
    list_filter = ('date', 'category')
    search_fields = ('paid_to', 'description')

@admin.register(CashLedger)
class CashLedgerAdmin(DatePrimaryKeyAdminMixin, ModelAdmin):
    compressed_fields = True
    list_display = ('date', 'opening_balance', 'billing_total', 'customer_receipts_total', 'purchase_total', 'expense_total', 'salary_total', 'adjustments_total', 'closing_balance')
    list_filter = ('date',)
    readonly_fields = ('date', 'opening_balance', 'billing_total', 'customer_receipts_total', 'purchase_total', 'expense_total', 'salary_total', 'adjustments_total', 'closing_balance')

@admin.register(BalanceAdjustment)
class BalanceAdjustmentAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('date', 'amount', 'reason', 'created_by')
    list_filter = ('date',)
    search_fields = ('reason',)


@admin.register(AuditLog)
class AuditLogAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('timestamp', 'user_name', 'user_role', 'model_name', 'object_id', 'action')
    list_filter = ('model_name', 'user_role')
    search_fields = ('user_name', 'action', 'model_name', 'object_id')
    readonly_fields = ('id', 'user', 'user_name', 'user_role', 'action', 'model_name', 'object_id', 'timestamp')


@admin.register(Notification)
class NotificationAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('created_at', 'module', 'action_type', 'title', 'actor_name', 'actor_role')
    list_filter = ('module', 'action_type', 'actor_role')
    search_fields = ('title', 'message', 'actor_name')
    readonly_fields = ('id', 'actor', 'actor_name', 'actor_role', 'actor_designation', 'action_type', 'module', 'title', 'message', 'object_id', 'created_at')


@admin.register(NotificationReceipt)
class NotificationReceiptAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('recipient', 'notification', 'is_read', 'read_at')
    list_filter = ('is_read', 'recipient', 'notification__module')
    search_fields = ('recipient__username', 'notification__title', 'notification__message')
    readonly_fields = ('id', 'notification', 'recipient', 'is_read', 'read_at')


@admin.register(DevicePushToken)
class DevicePushTokenAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ('user', 'platform', 'is_active', 'updated_at')
    list_filter = ('platform', 'is_active')
    search_fields = ('user__username', 'token')
