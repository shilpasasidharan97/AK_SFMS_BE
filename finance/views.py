from datetime import date
from rest_framework import viewsets, status, response, decorators
from rest_framework.permissions import IsAuthenticated
from users.permissions import IsOwner, IsManager, IsStaff
from .models import DailyBilling, Purchase, ExpenseCategory, Expense, CashLedger, BalanceAdjustment
from .serializers import (
    DailyBillingSerializer, PurchaseSerializer, ExpenseCategorySerializer,
    ExpenseSerializer, CashLedgerSerializer, BalanceAdjustmentSerializer
)

class DailyBillingViewSet(viewsets.ModelViewSet):
    queryset = DailyBilling.objects.all().order_by('-date')
    serializer_class = DailyBillingSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsStaff()]
        # For updates/deletes, check if historical in custom check
        return [IsStaff()]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def check_object_permissions(self, request, obj):
        super().check_object_permissions(request, obj)
        if self.action in ['update', 'partial_update', 'destroy']:
            # If historical date (before today), only Owner can edit/delete
            if obj.date < date.today():
                if request.user.role != 'OWNER':
                    self.permission_denied(
                        request,
                        message="Only owners can modify historical billing entries."
                    )


class PurchaseViewSet(viewsets.ModelViewSet):
    queryset = Purchase.objects.all().order_by('-date')
    serializer_class = PurchaseSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        # Only Owner can update/delete
        return [IsOwner()]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class ExpenseCategoryViewSet(viewsets.ModelViewSet):
    queryset = ExpenseCategory.objects.all().order_by('name')
    serializer_class = ExpenseCategorySerializer

    def get_permissions(self):
        # Categories can be listed by anyone, but created/deleted only by Owner
        if self.action in ['list', 'retrieve']:
            return [IsStaff()]
        return [IsOwner()]

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.is_system:
            return response.Response(
                {"detail": f"'{instance.name}' is a system-locked category and cannot be deleted."},
                status=status.HTTP_400_BAD_REQUEST
            )
        return super().destroy(request, *args, **kwargs)


class ExpenseViewSet(viewsets.ModelViewSet):
    queryset = Expense.objects.all().order_by('-date')
    serializer_class = ExpenseSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        # Only Owner can update/delete
        return [IsOwner()]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class CashLedgerViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CashLedger.objects.all().order_by('-date')
    serializer_class = CashLedgerSerializer
    permission_classes = [IsOwner]


class BalanceAdjustmentViewSet(viewsets.ModelViewSet):
    queryset = BalanceAdjustment.objects.all().order_by('-date')
    serializer_class = BalanceAdjustmentSerializer

    def get_permissions(self):
        return [IsOwner()]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
