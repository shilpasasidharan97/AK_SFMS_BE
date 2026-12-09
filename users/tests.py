from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

User = get_user_model()


class AssigneesEndpointTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner1", email="owner1@sfms.com", name="Owner One", role="OWNER", is_active=True)
        self.manager = User.objects.create_user(username="mgr1", email="mgr1@sfms.com", name="Manager One", role="MANAGER", is_active=True)
        self.staff = User.objects.create_user(username="staff1", email="staff1@sfms.com", name="Staff One", role="STAFF", is_active=True)
        self.default_u = User.objects.create_user(username="guest1", email="guest1@sfms.com", name="Guest", role="DEFAULT", is_active=True)

    def test_manager_can_fetch_active_assignees_excluding_default(self):
        self.client.force_authenticate(user=self.manager)
        res = self.client.get(reverse('user_assignees'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        usernames = [u['username'] for u in res.data]
        self.assertIn('owner1', usernames)
        self.assertIn('mgr1', usernames)
        self.assertIn('staff1', usernames)
        self.assertNotIn('guest1', usernames)

    def test_staff_cannot_fetch_assignees(self):
        self.client.force_authenticate(user=self.staff)
        res = self.client.get(reverse('user_assignees'))
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)


class AuthenticationAndRoleDesignationTests(APITestCase):
    def setUp(self):
        from defaults.models import Designation

        self.superadmin = User.objects.create_superuser(
            username="superadmin",
            email="super@sfms.com",
            password="superpassword123",
            name="Super Admin",
            role="OWNER",
        )
        self.owner = User.objects.create_user(
            username="shopowner",
            email="owner@sfms.com",
            password="ownerpassword123",
            name="Main Owner",
            role="OWNER",
        )
        self.other_owner = User.objects.create_user(
            username="owner2",
            email="owner2@sfms.com",
            password="ownerpassword123",
            name="Second Owner",
            role="OWNER",
        )
        self.cashier_desig, _ = Designation.objects.get_or_create(
            name="Cashier",
            defaults={"default_role": "STAFF", "is_active": True},
        )
        self.manager_desig, _ = Designation.objects.get_or_create(
            name="Shop Manager",
            defaults={"default_role": "MANAGER", "is_active": True},
        )

    def test_staff_creation_generates_name12345_hashed_password_and_login(self):
        from django.utils import timezone
        from users.utils import generate_default_password

        self.assertEqual(generate_default_password("Shilpa Sasidharan"), "shilpa12345")

        self.client.force_authenticate(user=self.owner)
        res = self.client.post(
            reverse('staff-list'),
            {
                "name": "Shilpa Sasidharan",
                "phone": "9847123456",
                "designation": self.cashier_desig.name,
                "join_date": timezone.localdate().isoformat(),
                "hourly_rate": "150.00",
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        username = res.data['user_username']
        self.assertNotIn('password', res.data)

        created_user = User.objects.get(username=username)
        # Never stored in plaintext in DB — only one-way cryptographic hash
        self.assertNotEqual(created_user.password, "shilpa12345")
        self.assertNotIn("shilpa12345", created_user.password)
        self.assertTrue(created_user.check_password("shilpa12345"))
        self.assertEqual(created_user.designation_id, self.cashier_desig.id)
        self.assertEqual(created_user.designation_name, "Cashier")
        self.assertEqual(created_user.role, "STAFF")

        # Verify real username + password login
        self.client.force_authenticate(user=None)
        login_res = self.client.post(
            reverse('token_obtain_pair'),
            {"username": username, "password": "shilpa12345"},
            format='json',
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        self.assertEqual(login_res.data['user']['designation_name'], 'Cashier')
        self.assertEqual(login_res.data['user']['role'], 'STAFF')

    def test_owner_creates_by_designation_and_cannot_create_or_modify_owners(self):
        self.client.force_authenticate(user=self.owner)

        # Owner cannot create another OWNER via API (only Super Admin registers Owners)
        bad_owner = self.client.post(
            reverse('user-list'),
            {"name": "Rogue Owner", "username": "rogueowner", "role": "OWNER"},
            format='json',
        )
        self.assertEqual(bad_owner.status_code, status.HTTP_403_FORBIDDEN)

        # Owner cannot deactivate another OWNER
        bad_patch = self.client.patch(
            reverse('user-detail', args=[self.other_owner.id]),
            {"is_active": False},
            format='json',
        )
        self.assertEqual(bad_patch.status_code, status.HTTP_403_FORBIDDEN)

        # Owner creates a Manager account purely by selecting Designation
        ok_res = self.client.post(
            reverse('user-list'),
            {
                "name": "Arun Menon",
                "username": "arunm",
                "designation": str(self.manager_desig.id),
            },
            format='json',
        )
        self.assertEqual(ok_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ok_res.data['role'], 'MANAGER')
        self.assertEqual(ok_res.data['designation_name'], 'Shop Manager')
        arun = User.objects.get(username='arunm')
        self.assertTrue(arun.check_password('arun12345'))
        self.assertNotIn('arun12345', arun.password)

        # Super Admin CAN register a new Owner
        self.client.force_authenticate(user=self.superadmin)
        super_res = self.client.post(
            reverse('user-list'),
            {"name": "Partner Owner", "username": "partnerowner", "role": "OWNER", "password": "StrongPass!99"},
            format='json',
        )
        self.assertEqual(super_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(super_res.data['role'], 'OWNER')
        self.assertEqual(super_res.data['designation_name'], 'Owner')

    def test_me_endpoint_change_password_and_admin_owner_vs_staff_views(self):
        from django.contrib.admin.sites import AdminSite
        from django.test import RequestFactory
        from users.admin import OwnerUserAdmin, StaffUserAdmin
        from users.models import OwnerUser, StaffUser

        staff_user = User.objects.create_user(
            username="kiran",
            name="Kiran Das",
            role="STAFF",
            designation=self.cashier_desig,
            password="kiran12345",
        )

        # /auth/me/ returns live designation_name
        self.client.force_authenticate(user=staff_user)
        me_res = self.client.get(reverse('current_user'))
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data['designation_name'], 'Cashier')
        self.assertTrue(me_res.data['is_first_login'])

        # Change password updates hash and clears is_first_login
        cp_res = self.client.post(
            reverse('change_password'),
            {"current_password": "kiran12345", "new_password": "NewSecurePassword9"},
            format='json',
        )
        self.assertEqual(cp_res.status_code, status.HTTP_200_OK)
        staff_user.refresh_from_db()
        self.assertFalse(staff_user.is_first_login)
        self.assertTrue(staff_user.check_password("NewSecurePassword9"))
        self.assertFalse(staff_user.check_password("kiran12345"))

        # Django Admin OwnerUserAdmin vs StaffUserAdmin cleanly separate Owners and remaining Staff
        req = RequestFactory().get('/admin/')
        req.user = self.superadmin
        site = AdminSite()

        owner_qs = OwnerUserAdmin(OwnerUser, site).get_queryset(req)
        staff_qs = StaffUserAdmin(StaffUser, site).get_queryset(req)

        owner_usernames = set(owner_qs.values_list('username', flat=True))
        staff_usernames = set(staff_qs.values_list('username', flat=True))

        self.assertIn('shopowner', owner_usernames)
        self.assertNotIn('kiran', owner_usernames)
        self.assertIn('kiran', staff_usernames)
        self.assertNotIn('shopowner', staff_usernames)

    def test_superadmin_owner_creation_form_no_email_and_autogenerated_password(self):
        from users.forms import OwnerUserCreationForm

        form1 = OwnerUserCreationForm(data={"username": "ak_owner1", "name": "Shilpa Sasidharan"})
        self.assertTrue(form1.is_valid(), form1.errors)
        owner1 = form1.save()
        self.assertEqual(owner1.role, "OWNER")
        self.assertIsNone(owner1.email)
        self.assertTrue(owner1.check_password("shilpa12345"))
        self.assertNotIn("shilpa12345", owner1.password)

        # Creating a second owner without email also succeeds cleanly (no unique "" collision)
        form2 = OwnerUserCreationForm(data={"username": "ak_owner2", "name": "Ramesh Nair"})
        self.assertTrue(form2.is_valid(), form2.errors)
        owner2 = form2.save()
        self.assertEqual(owner2.role, "OWNER")
        self.assertIsNone(owner2.email)
        self.assertTrue(owner2.check_password("ramesh12345"))

        # Editing an owner whose email was "" (empty string) normalizes to NULL and never raises IntegrityError
        owner1.email = ""
        owner1.save()
        owner2.email = ""
        owner2.save()
        owner1.refresh_from_db()
        owner2.refresh_from_db()
        self.assertIsNone(owner1.email)
        self.assertIsNone(owner2.email)

