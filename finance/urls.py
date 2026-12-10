from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    DailyBillingViewSet, PurchaseViewSet, ExpenseCategoryViewSet,
    ExpenseViewSet, CashLedgerViewSet, BalanceAdjustmentViewSet,
    DashboardSummaryView, AuditLogListView, ReportsSummaryView, ReportsExportView,
    NotificationViewSet,
)

router = DefaultRouter()
router.register(r'billing', DailyBillingViewSet, basename='billing')
router.register(r'purchases', PurchaseViewSet, basename='purchase')
router.register(r'categories', ExpenseCategoryViewSet, basename='category')
router.register(r'expenses', ExpenseViewSet, basename='expense')
router.register(r'ledger', CashLedgerViewSet, basename='ledger')
router.register(r'adjustments', BalanceAdjustmentViewSet, basename='adjustment')
router.register(r'notifications', NotificationViewSet, basename='notification')

urlpatterns = [
    path('dashboard/summary/', DashboardSummaryView.as_view(), name='dashboard-summary'),
    path('audit-logs/', AuditLogListView.as_view(), name='audit-logs'),
    path('reports/summary/', ReportsSummaryView.as_view(), name='reports-summary'),
    path('reports/export/', ReportsExportView.as_view(), name='reports-export'),
    path('', include(router.urls)),
]
