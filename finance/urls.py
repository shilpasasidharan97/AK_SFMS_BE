from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    DailyBillingViewSet, PurchaseViewSet, ExpenseCategoryViewSet,
    ExpenseViewSet, CashLedgerViewSet, BalanceAdjustmentViewSet
)

router = DefaultRouter()
router.register(r'billing', DailyBillingViewSet, basename='billing')
router.register(r'purchases', PurchaseViewSet, basename='purchase')
router.register(r'categories', ExpenseCategoryViewSet, basename='category')
router.register(r'expenses', ExpenseViewSet, basename='expense')
router.register(r'ledger', CashLedgerViewSet, basename='ledger')
router.register(r'adjustments', BalanceAdjustmentViewSet, basename='adjustment')

urlpatterns = [
    path('', include(router.urls)),
]
