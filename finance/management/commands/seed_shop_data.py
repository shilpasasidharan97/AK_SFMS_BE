import random
from datetime import date, timedelta, datetime, timezone as datetime_timezone
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.db.models.signals import post_save, post_delete

from users.models import CustomUser
from defaults.models import Designation
from staff.models import StaffProfile, AttendanceRecord, AdvanceLoan, SalarySlip
from finance.models import DailyBilling, Purchase, ExpenseCategory, Expense, CashLedger, BalanceAdjustment
from finance.ledger_services import cascade_ledger_from
from notes.models import NoticeNote

# Import signal handlers to disconnect them during seeding
from finance.signals import (
    billing_saved, billing_deleted, purchase_saved, purchase_deleted,
    expense_saved, expense_deleted, adjustment_saved, adjustment_deleted
)
from staff.signals import salary_saved, salary_deleted

class Command(BaseCommand):
    help = "Seeds the database with 30 days of consistent shop financial data"

    def handle(self, *args, **options):
        self.stdout.write("Disconnecting signals for fast seeding...")
        # Disconnect signals
        post_save.disconnect(billing_saved, sender=DailyBilling)
        post_delete.disconnect(billing_deleted, sender=DailyBilling)
        post_save.disconnect(purchase_saved, sender=Purchase)
        post_delete.disconnect(purchase_deleted, sender=Purchase)
        post_save.disconnect(expense_saved, sender=Expense)
        post_delete.disconnect(expense_deleted, sender=Expense)
        post_save.disconnect(adjustment_saved, sender=BalanceAdjustment)
        post_delete.disconnect(adjustment_deleted, sender=BalanceAdjustment)
        post_save.disconnect(salary_saved, sender=SalarySlip)
        post_delete.disconnect(salary_deleted, sender=SalarySlip)

        try:
            with transaction.atomic():
                self.stdout.write("Clearing existing data...")
                CustomUser.objects.all().delete()
                StaffProfile.objects.all().delete()
                AttendanceRecord.objects.all().delete()
                AdvanceLoan.objects.all().delete()
                SalarySlip.objects.all().delete()
                DailyBilling.objects.all().delete()
                Purchase.objects.all().delete()
                ExpenseCategory.objects.all().delete()
                Expense.objects.all().delete()
                CashLedger.objects.all().delete()
                BalanceAdjustment.objects.all().delete()

                self.stdout.write("Creating seed users...")
                User = get_user_model()
                owner = User.objects.create_user(
                    email="rahul@sfms.com",
                    username="rahul",
                    name="Rahul",
                    role="OWNER",
                    is_first_login=False,
                    is_staff=True,
                    is_superuser=True
                )
                owner.set_password("rahul1234")
                owner.save()

                manager = User.objects.create_user(
                    email="pooja@sfms.com",
                    username="pooja",
                    name="Pooja",
                    role="MANAGER",
                    is_first_login=True
                )
                manager.set_password("pooja1234")
                manager.save()

                cashier = User.objects.create_user(
                    email="amit@sfms.com",
                    username="amit",
                    name="Amit",
                    role="STAFF",
                    is_first_login=True
                )
                cashier.set_password("amit1234")
                cashier.save()

                default_user = User.objects.create_user(
                    email="default@sfms.com",
                    username="default",
                    name="Default View",
                    role="DEFAULT",
                    is_first_login=False
                )
                default_user.set_password("default1234")
                default_user.save()

                self.stdout.write("Creating designations...")
                desig_cashier, _ = Designation.objects.get_or_create(name="Cashier", defaults={"default_role": "STAFF", "is_active": True})
                desig_manager, _ = Designation.objects.get_or_create(name="Manager", defaults={"default_role": "MANAGER", "is_active": True})
                desig_delivery, _ = Designation.objects.get_or_create(name="Delivery Associate", defaults={"default_role": "STAFF", "is_active": True})
                desig_security, _ = Designation.objects.get_or_create(name="Security Guard", defaults={"default_role": "STAFF", "is_active": True})
                Designation.objects.get_or_create(name="Helper", defaults={"default_role": "STAFF", "is_active": True})

                self.stdout.write("Creating staff profiles...")
                staff_1 = StaffProfile.objects.create(user=cashier, name="Amit Kumar", phone="9876543210", designation=desig_cashier, join_date="2025-01-15", hourly_rate=Decimal("50.00"), full_day_hours=Decimal("12.00"), half_day_hours=Decimal("6.00"))
                staff_2 = StaffProfile.objects.create(user=manager, name="Pooja Sharma", phone="9876543211", designation=desig_manager, join_date="2024-06-10", hourly_rate=Decimal("80.00"), full_day_hours=Decimal("12.00"), half_day_hours=Decimal("6.00"))
                staff_3 = StaffProfile.objects.create(name="Vikram Singh", phone="9876543212", designation=desig_delivery, join_date="2025-03-01", hourly_rate=Decimal("40.00"), full_day_hours=Decimal("12.00"), half_day_hours=Decimal("6.00"))
                staff_4 = StaffProfile.objects.create(name="Rohan Mehta", phone="9876543213", designation=desig_security, join_date="2025-02-20", hourly_rate=Decimal("35.00"), full_day_hours=Decimal("12.00"), half_day_hours=Decimal("6.00"))

                self.stdout.write("Creating expense categories...")
                cat_rent = ExpenseCategory.objects.create(name="Rent", is_fixed=True, fixed_amount=20000, is_system=True, show_in_quick_expense=False)
                cat_elec = ExpenseCategory.objects.create(name="Electricity", is_fixed=True, fixed_amount=4500, is_system=True, show_in_quick_expense=False)
                cat_salary = ExpenseCategory.objects.create(name="Salaries", is_system=True, show_in_quick_expense=False)
                cat_logistics = ExpenseCategory.objects.create(name="Logistics & Transport", is_system=False, show_in_quick_expense=True)
                cat_repairs = ExpenseCategory.objects.create(name="Maintenance & Repairs", is_system=False, show_in_quick_expense=True)
                cat_hospitality = ExpenseCategory.objects.create(name="Snacks & Hospitality", is_system=False, show_in_quick_expense=True)
                cat_misc = ExpenseCategory.objects.create(name="Miscellaneous", is_system=True, show_in_quick_expense=True)

                # Set up helper arrays
                suppliers = ["Sharma Distributors", "Metro Cash & Carry", "Universal Paper Corp", "Apex Logistics", "Garg Wholesale Traders", "Royal Packaging"]
                shop_sources = ["Local Wholesale Market", "Reliance Smart", "D-Mart", "Supermarket Outlet", "Hardware Depot"]

                today = date.today()
                start_date = today - timedelta(days=30)

                self.stdout.write("Creating historical advance loan for Vikram Singh...")
                # Loan date: May 10, 2026 (or 10th of previous month)
                prev_month_date = date(start_date.year, start_date.month, 10)
                loan = AdvanceLoan.objects.create(
                    date=prev_month_date,
                    staff=staff_3,
                    amount=Decimal("5000.00"),
                    reason="Family medical emergency",
                    monthly_deduction=Decimal("1000.00"),
                    total_repaid=Decimal("1000.00") # 1000 repaid in previous month salary deduction
                )
                # Note: save() auto-computes remaining_balance to 4000

                self.stdout.write("Creating salary slips for May 2026...")
                salary_date = date(start_date.year, start_date.month, 1) # June 1st is typical disbursement date
                # We save slips as paid on June 1st (date_obj = 2026-06-01, or start_date relative)
                disbursement_date = datetime(start_date.year, start_date.month, 1, 10, 0, tzinfo=datetime_timezone.utc)
                
                slip_1 = SalarySlip.objects.create(staff=staff_1, month="2026-05", working_days=31, present_days=31, hourly_rate_snapshot=Decimal("50.00"), total_hours=Decimal("372.00"), gross=Decimal("18600.00"), advance_deduction=Decimal("0.00"), other_deduction=Decimal("0.00"), net=Decimal("18600.00"), is_paid=True, payment_date=disbursement_date, payment_mode="BANK_TRANSFER", notes="Paid on time")
                slip_2 = SalarySlip.objects.create(staff=staff_2, month="2026-05", working_days=31, present_days=31, hourly_rate_snapshot=Decimal("80.00"), total_hours=Decimal("372.00"), gross=Decimal("29760.00"), advance_deduction=Decimal("0.00"), other_deduction=Decimal("0.00"), net=Decimal("29760.00"), is_paid=True, payment_date=disbursement_date, payment_mode="BANK_TRANSFER", notes="Paid on time")
                slip_3 = SalarySlip.objects.create(staff=staff_3, month="2026-05", working_days=31, present_days=29, hourly_rate_snapshot=Decimal("40.00"), total_hours=Decimal("348.00"), gross=Decimal("13920.00"), advance_deduction=Decimal("1000.00"), other_deduction=Decimal("500.00"), net=Decimal("12420.00"), is_paid=True, payment_date=disbursement_date, payment_mode="CASH", notes="Salary adjusted for 2 absent days and advance repayment")
                slip_4 = SalarySlip.objects.create(staff=staff_4, month="2026-05", working_days=31, present_days=30, hourly_rate_snapshot=Decimal("35.00"), total_hours=Decimal("360.00"), gross=Decimal("12600.00"), advance_deduction=Decimal("0.00"), other_deduction=Decimal("200.00"), net=Decimal("12400.00"), is_paid=True, payment_date=disbursement_date, payment_mode="CASH", notes="Paid")

                # Create corresponding salary expenses in finance app
                for slip in [slip_1, slip_2, slip_3, slip_4]:
                    Expense.objects.create(
                        date=slip.payment_date.date(),
                        category=cat_salary,
                        paid_to=slip.staff.name,
                        description=f"Disbursed Salary for {slip.month}. {slip.notes}",
                        amount=slip.net,
                        created_by=owner
                    )

                self.stdout.write("Generating 30 days of transactional history...")
                for i in range(30, -1, -1):
                    current_date = today - timedelta(days=i)
                    day_of_month = current_date.day

                    # 1. Billing (Income)
                    total_bills = random.randint(15, 35)
                    cash_amount = Decimal(str(random.randint(3000, 7000)))
                    gpay_amount = Decimal(str(random.randint(5000, 11000)))
                    grand_total = cash_amount + gpay_amount
                    DailyBilling.objects.create(
                        date=current_date,
                        total_bills=total_bills,
                        cash_amount=cash_amount,
                        gpay_amount=gpay_amount,
                        grand_total=grand_total,
                        note="Seeded daily billing" if i == 0 else "",
                        created_by=cashier
                    )

                    # 2. Purchases
                    if random.random() > 0.4:
                        supplier_name = random.choice(suppliers)
                        purchase_amount = Decimal(str(random.randint(2000, 6000)))
                        Purchase.objects.create(
                            date=current_date,
                            type="Supplier",
                            supplier_name=supplier_name,
                            description="Inventory bulk purchase",
                            amount=purchase_amount,
                            payment_mode="GPAY" if random.random() > 0.5 else "CASH",
                            note="Seeded bulk purchase",
                            created_by=manager
                        )
                    if random.random() > 0.6:
                        purchased_from = random.choice(shop_sources)
                        purchase_amount = Decimal(str(random.randint(300, 1300)))
                        Purchase.objects.create(
                            date=current_date,
                            type="Shop",
                            purchased_from=purchased_from,
                            description="Ad-hoc supplies",
                            amount=purchase_amount,
                            payment_mode="CASH",
                            note="Direct shop purchase",
                            created_by=manager
                        )

                    # 3. Expenses
                    # Fixed Rent on the 1st
                    if day_of_month == 1:
                        Expense.objects.create(
                            date=current_date,
                            category=cat_rent,
                            paid_to="Building Landlord",
                            description="Monthly commercial shop rent",
                            amount=Decimal("20000.00"),
                            created_by=manager
                        )
                    # Fixed Electricity on the 10th
                    if day_of_month == 10:
                        Expense.objects.create(
                            date=current_date,
                            category=cat_elec,
                            paid_to="State Electricity Board",
                            description="Monthly power utility bill",
                            amount=Decimal("4500.00"),
                            created_by=manager
                        )
                    # Random snack/misc expense
                    if random.random() > 0.3:
                        misc_category = random.choice([cat_hospitality, cat_misc])
                        misc_amount = Decimal(str(random.randint(100, 500)))
                        Expense.objects.create(
                            date=current_date,
                            category=misc_category,
                            paid_to="Local Vendor Stall",
                            description="Daily operational expense",
                            amount=misc_amount,
                            created_by=manager
                        )

                    # 4. Cash Adjustment (15th of the month)
                    if day_of_month == 15:
                        BalanceAdjustment.objects.create(
                            date=current_date,
                            amount=Decimal("-10000.00"),
                            reason="Deposited excess cash to bank account",
                            created_by=owner
                        )

                    # 5. Attendance records for each staff member on this day
                    for staff in [staff_1, staff_2, staff_3, staff_4]:
                        status_val = "PRESENT"
                        hours_val = staff.full_day_hours
                        
                        if staff == staff_3 and i == 12:
                            status_val = "ABSENT"
                            hours_val = Decimal("0.00")
                        elif staff == staff_3 and i == 5:
                            status_val = "LEAVE"
                            hours_val = Decimal("0.00")
                        elif staff == staff_4 and (i == 18 or i == 8):
                            status_val = "HALF"
                            hours_val = staff.half_day_hours
                        elif staff == staff_1 and i == 3:
                            status_val = "CUSTOM"
                            hours_val = Decimal("13.00")
                            
                        AttendanceRecord.objects.create(
                            date=current_date,
                            staff=staff,
                            status=status_val,
                            hours_worked=hours_val,
                            leave_type="",
                            approval_status="APPROVED",
                            submitted_by=owner,
                            reviewed_by=owner,
                            reviewed_at=timezone.now()
                        )

                # Create 3 notice notes
                self.stdout.write("Creating mock notice board notes...")
                NoticeNote.objects.create(
                    date=today,
                    title="Sunday Market Closure",
                    body="Wholesale market will remain closed tomorrow due to the festival. Daily purchases should be deferred to Monday morning.",
                    is_pinned=True,
                    assigned_to="Pooja",
                    created_by=owner
                )
                NoticeNote.objects.create(
                    date=today,
                    title="Verify GPay Daily Limits",
                    body="Bank limits for GPay transactions reset at midnight. Keep cash ready for Sharma Distributors bulk drop tomorrow.",
                    is_pinned=True,
                    assigned_to="Rahul",
                    created_by=owner
                )
                NoticeNote.objects.create(
                    date=today + timedelta(days=2),
                    title="Salary Disbursement Due",
                    body="Prepare salary sheets for the current month and cross-reference with Vikram's advance balance.",
                    is_pinned=False,
                    assigned_to="Rahul",
                    due_date=today + timedelta(days=2),
                    created_by=owner
                )

                self.stdout.write("Running cash flow cascading recalculation from seed start date...")
                # Reconnect signals first so the cascade trigger updates subsequent records if needed
                # (or we just run it directly since signals are disconnected inside transaction block)
                cascade_ledger_from(start_date)

                self.stdout.write(self.style.SUCCESS("Successfully seeded database with consistent historical data!"))
                
        finally:
            self.stdout.write("Reconnecting signals...")
            # Reconnect signals
            post_save.connect(billing_saved, sender=DailyBilling)
            post_delete.connect(billing_deleted, sender=DailyBilling)
            post_save.connect(purchase_saved, sender=Purchase)
            post_delete.connect(purchase_deleted, sender=Purchase)
            post_save.connect(expense_saved, sender=Expense)
            post_delete.connect(expense_deleted, sender=Expense)
            post_save.connect(adjustment_saved, sender=BalanceAdjustment)
            post_delete.connect(adjustment_deleted, sender=BalanceAdjustment)
            post_save.connect(salary_saved, sender=SalarySlip)
            post_delete.connect(salary_deleted, sender=SalarySlip)
