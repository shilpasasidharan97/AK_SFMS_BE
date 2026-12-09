from rest_framework import serializers
from .models import DailyBilling, Purchase, ExpenseCategory, Expense, CashLedger, BalanceAdjustment
from users.serializers import UserSerializer

class DailyBillingSerializer(serializers.ModelSerializer):
    created_by_detail = UserSerializer(source='created_by', read_only=True)
    grand_total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = DailyBilling
        fields = ['date', 'total_bills', 'cash_amount', 'gpay_amount', 'grand_total', 'note', 'created_by', 'created_by_detail']
        read_only_fields = ['created_by']


class PurchaseSerializer(serializers.ModelSerializer):
    created_by_detail = UserSerializer(source='created_by', read_only=True)

    class Meta:
        model = Purchase
        fields = ['id', 'date', 'type', 'supplier_name', 'purchased_from', 'description', 'amount', 'payment_mode', 'note', 'created_by', 'created_by_detail']
        read_only_fields = ['id', 'created_by']


class ExpenseCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpenseCategory
        fields = ['id', 'name', 'is_fixed', 'fixed_amount', 'is_system', 'show_in_quick_expense']
        read_only_fields = ['id', 'is_system', 'show_in_quick_expense']


class ExpenseSerializer(serializers.ModelSerializer):
    created_by_detail = UserSerializer(source='created_by', read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True)

    class Meta:
        model = Expense
        fields = ['id', 'date', 'category', 'category_name', 'paid_to', 'description', 'amount', 'receipt', 'note', 'created_by', 'created_by_detail']
        read_only_fields = ['id', 'created_by']


class CashLedgerSerializer(serializers.ModelSerializer):
    class Meta:
        model = CashLedger
        fields = '__all__'
        read_only_fields = ['date', 'opening_balance', 'billing_total', 'purchase_total', 'expense_total', 'salary_total', 'adjustments_total', 'closing_balance']


class BalanceAdjustmentSerializer(serializers.ModelSerializer):
    created_by_detail = UserSerializer(source='created_by', read_only=True)

    class Meta:
        model = BalanceAdjustment
        fields = ['id', 'date', 'amount', 'reason', 'created_by', 'created_by_detail']
        read_only_fields = ['id', 'created_by']
