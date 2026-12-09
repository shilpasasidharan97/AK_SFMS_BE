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

