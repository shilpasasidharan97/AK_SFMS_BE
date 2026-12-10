from decimal import Decimal
from django.db import transaction
from django.db.models import Sum
from django.db.models.deletion import ProtectedError
from rest_framework import viewsets, status, response
from users.permissions import IsOwner, IsManager
from finance.ledger_services import cascade_ledger_from
from finance.audit_services import record_audit_log
from finance.notification_services import build_field_diff
from .models import Vendor, VendorPayment, Customer, CustomerSale, CustomerPayment
from .serializers import (
    VendorSerializer,
    VendorPaymentSerializer,
    CustomerSerializer,
    CustomerSaleSerializer,
    CustomerPaymentSerializer,
)


class VendorViewSet(viewsets.ModelViewSet):
    queryset = Vendor.objects.select_related('vendor_type').all().order_by('name')
    serializer_class = VendorSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        return [IsOwner()]

    def perform_create(self, serializer):
        vendor = serializer.save()
        record_audit_log(
            self.request.user,
            f"Added vendor: {vendor.name}",
            'Vendor',
            vendor.id,
            details={'fields': {'Name': vendor.name, 'Phone': vendor.phone, 'Type': vendor.vendor_type.name if vendor.vendor_type_id else '—', 'Company': vendor.company_name or '—'}},
        )

    def perform_update(self, serializer):
        old = serializer.instance
        before = {'Name': old.name, 'Phone': old.phone, 'Company': old.company_name or '—', 'Active': 'Yes' if old.is_active else 'No'}
        vendor = serializer.save()
        after = {'Name': vendor.name, 'Phone': vendor.phone, 'Company': vendor.company_name or '—', 'Active': 'Yes' if vendor.is_active else 'No'}
        record_audit_log(
            self.request.user,
            f"Updated vendor: {vendor.name}",
            'Vendor',
            vendor.id,
            details=build_field_diff(before, after),
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        vid, vname = instance.id, instance.name
        try:
            self.perform_destroy(instance)
        except ProtectedError:
            return response.Response(
                {"detail": "Cannot delete vendor with existing purchases or payments. Deactivate the vendor instead."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        record_audit_log(request.user, f"Deleted vendor: {vname}", 'Vendor', vid)
        return response.Response(status=status.HTTP_204_NO_CONTENT)


class VendorPaymentViewSet(viewsets.ModelViewSet):
    queryset = VendorPayment.objects.select_related('vendor', 'purchase', 'created_by').all().order_by('-date', '-created_at')
    serializer_class = VendorPaymentSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        return [IsOwner()]

    def get_queryset(self):
        qs = super().get_queryset()
        vendor_id = self.request.query_params.get('vendor')
        if vendor_id:
            qs = qs.filter(vendor_id=vendor_id)
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        payment = serializer.save(created_by=self.request.user)
        if payment.purchase_id:
            total_paid = (
                VendorPayment.objects.filter(purchase_id=payment.purchase_id)
                .aggregate(total=Sum('amount'))['total']
                or Decimal('0.00')
            )
            payment.purchase.amount_paid = total_paid
            payment.purchase.save(update_fields=['amount_paid', 'updated_at'])
        record_audit_log(
            self.request.user,
            f"Recorded payment to vendor {payment.vendor.name} (₹{payment.amount}, {payment.get_payment_mode_display()})",
            'VendorPayment',
            payment.id,
            details={
                'fields': {
                    'Date': str(payment.date),
                    'Vendor': payment.vendor.name,
                    'Amount': f"₹{payment.amount}",
                    'Mode': payment.get_payment_mode_display(),
                    'Added to Expense': 'Yes' if payment.add_to_expense else 'No',
                    'Notes': payment.notes or '—',
                }
            },
        )

    @transaction.atomic
    def perform_update(self, serializer):
        old_date = serializer.instance.date
        old_purchase_id = serializer.instance.purchase_id
        payment = serializer.save()

        affected_purchase_ids = {pid for pid in [old_purchase_id, payment.purchase_id] if pid}
        from finance.models import Purchase
        for pid in affected_purchase_ids:
            total_paid = (
                VendorPayment.objects.filter(purchase_id=pid)
                .aggregate(total=Sum('amount'))['total']
                or Decimal('0.00')
            )
            Purchase.objects.filter(pk=pid).update(amount_paid=total_paid)

        if old_date != payment.date:
            cascade_ledger_from(min(old_date, payment.date))
        record_audit_log(
            self.request.user,
            f"Updated payment to vendor {payment.vendor.name} (₹{payment.amount})",
            'VendorPayment',
            payment.id,
        )

    def perform_destroy(self, instance):
        pid, vname, amt = instance.id, instance.vendor.name, instance.amount
        instance.delete()
        record_audit_log(
            self.request.user,
            f"Deleted payment to vendor {vname} (₹{amt})",
            'VendorPayment',
            pid,
        )


class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.all().order_by('name')
    serializer_class = CustomerSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        return [IsOwner()]

    def perform_create(self, serializer):
        customer = serializer.save()
        record_audit_log(
            self.request.user,
            f"Added customer: {customer.name}",
            'Customer',
            customer.id,
            details={'fields': {'Name': customer.name, 'Phone': customer.phone, 'Address': customer.address or '—'}},
        )

    def perform_update(self, serializer):
        old = serializer.instance
        before = {'Name': old.name, 'Phone': old.phone, 'Address': old.address or '—', 'Active': 'Yes' if old.is_active else 'No'}
        customer = serializer.save()
        after = {'Name': customer.name, 'Phone': customer.phone, 'Address': customer.address or '—', 'Active': 'Yes' if customer.is_active else 'No'}
        record_audit_log(
            self.request.user,
            f"Updated customer: {customer.name}",
            'Customer',
            customer.id,
            details=build_field_diff(before, after),
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        cid, cname = instance.id, instance.name
        try:
            self.perform_destroy(instance)
        except ProtectedError:
            return response.Response(
                {"detail": "Cannot delete customer with existing purchases or payments. Deactivate the customer instead."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        record_audit_log(request.user, f"Deleted customer: {cname}", 'Customer', cid)
        return response.Response(status=status.HTTP_204_NO_CONTENT)


class CustomerSaleViewSet(viewsets.ModelViewSet):
    queryset = CustomerSale.objects.select_related('customer', 'created_by').all().order_by('-date', '-created_at')
    serializer_class = CustomerSaleSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        return [IsOwner()]

    def get_queryset(self):
        qs = super().get_queryset()
        customer_id = self.request.query_params.get('customer')
        if customer_id:
            qs = qs.filter(customer_id=customer_id)
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        initial_paid = serializer.validated_data.pop('initial_paid_amount', None)
        include_in_ledger = serializer.validated_data.pop('include_in_ledger', False)
        customer = serializer.validated_data['customer']
        total = Decimal(str(serializer.validated_data['total_amount']))
        payment_mode = serializer.validated_data.get('payment_mode', 'CREDIT')

        if initial_paid is not None:
            paid_now = Decimal(str(initial_paid))
        elif payment_mode == 'CREDIT':
            paid_now = Decimal('0.00')
        else:
            paid_now = total

        stored_mode = 'CREDIT' if paid_now == Decimal('0.00') else payment_mode
        sale = serializer.save(
            created_by=self.request.user,
            amount_paid=paid_now,
            payment_mode=stored_mode,
        )
        if paid_now > Decimal('0.00'):
            CustomerPayment.objects.create(
                customer=customer,
                sale=sale,
                date=sale.date,
                amount=paid_now,
                payment_mode=stored_mode,
                include_in_ledger=bool(include_in_ledger),
                notes=sale.notes or f"Upfront payment for {sale.description}",
                created_by=self.request.user,
            )
        record_audit_log(
            self.request.user,
            f"Logged sale for customer {customer.name}: {sale.description} (₹{sale.total_amount})",
            'CustomerSale',
            sale.id,
            details={
                'fields': {
                    'Date': str(sale.date),
                    'Customer': customer.name,
                    'Description': sale.description,
                    'Total Amount': f"₹{sale.total_amount}",
                    'Paid Now': f"₹{sale.amount_paid}",
                    'Mode': sale.payment_mode,
                }
            },
        )

    def perform_update(self, serializer):
        sale = serializer.save()
        record_audit_log(
            self.request.user,
            f"Updated sale for customer {sale.customer.name}: {sale.description} (₹{sale.total_amount})",
            'CustomerSale',
            sale.id,
        )

    def perform_destroy(self, instance):
        sid, cname, desc, amt = instance.id, instance.customer.name, instance.description, instance.total_amount
        instance.delete()
        record_audit_log(
            self.request.user,
            f"Deleted sale for customer {cname}: {desc} (₹{amt})",
            'CustomerSale',
            sid,
        )


class CustomerPaymentViewSet(viewsets.ModelViewSet):
    queryset = CustomerPayment.objects.select_related('customer', 'sale', 'created_by').all().order_by('-date', '-created_at')
    serializer_class = CustomerPaymentSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'create']:
            return [IsManager()]
        return [IsOwner()]

    def get_queryset(self):
        qs = super().get_queryset()
        customer_id = self.request.query_params.get('customer')
        if customer_id:
            qs = qs.filter(customer_id=customer_id)
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        payment = serializer.save(created_by=self.request.user)
        if payment.sale_id:
            total_paid = (
                CustomerPayment.objects.filter(sale_id=payment.sale_id)
                .aggregate(total=Sum('amount'))['total']
                or Decimal('0.00')
            )
            payment.sale.amount_paid = total_paid
            payment.sale.save(update_fields=['amount_paid', 'updated_at'])
        record_audit_log(
            self.request.user,
            f"Recorded payment from customer {payment.customer.name} (₹{payment.amount}, {payment.get_payment_mode_display()})",
            'CustomerPayment',
            payment.id,
            details={
                'fields': {
                    'Date': str(payment.date),
                    'Customer': payment.customer.name,
                    'Amount': f"₹{payment.amount}",
                    'Mode': payment.get_payment_mode_display(),
                    'In Ledger': 'Yes' if payment.include_in_ledger else 'No',
                    'Notes': payment.notes or '—',
                }
            },
        )

    @transaction.atomic
    def perform_update(self, serializer):
        old_date = serializer.instance.date
        old_sale_id = serializer.instance.sale_id
        payment = serializer.save()

        affected_sale_ids = {sid for sid in [old_sale_id, payment.sale_id] if sid}
        for sid in affected_sale_ids:
            total_paid = (
                CustomerPayment.objects.filter(sale_id=sid)
                .aggregate(total=Sum('amount'))['total']
                or Decimal('0.00')
            )
            CustomerSale.objects.filter(pk=sid).update(amount_paid=total_paid)

        if old_date != payment.date:
            cascade_ledger_from(min(old_date, payment.date))
        record_audit_log(
            self.request.user,
            f"Updated payment from customer {payment.customer.name} (₹{payment.amount})",
            'CustomerPayment',
            payment.id,
        )

    def perform_destroy(self, instance):
        pid, cname, amt = instance.id, instance.customer.name, instance.amount
        instance.delete()
        record_audit_log(
            self.request.user,
            f"Deleted payment from customer {cname} (₹{amt})",
            'CustomerPayment',
            pid,
        )
