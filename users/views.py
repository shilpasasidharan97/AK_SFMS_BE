from rest_framework import viewsets, status, response, views
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.views import TokenObtainPairView
from finance.audit_services import record_audit_log
from .models import CustomUser
from .serializers import UserSerializer, ChangePasswordSerializer, CustomTokenObtainPairSerializer
from .permissions import IsOwner, IsManager


class CurrentUserView(views.APIView):
    """
    Returns live profile, role, and designation of the authenticated user.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        serializer = UserSerializer(request.user, context={'request': request})
        return response.Response(serializer.data, status=status.HTTP_200_OK)


class AssigneeListView(views.APIView):
    """
    Lightweight read-only list of active users from DB for Note/Task assignment.
    Accessible to Owner and Manager roles.
    """
    permission_classes = [IsManager]

    def get(self, request, *args, **kwargs):
        active_users = (
            CustomUser.objects.select_related('designation', 'staff_profile', 'staff_profile__designation')
            .filter(is_active=True)
            .exclude(role='DEFAULT')
            .order_by('name', 'username')
        )
        data = [
            {
                'id': str(u.id),
                'username': u.username,
                'name': u.name or u.username,
                'role': u.role,
                'designation_name': u.designation_name,
            }
            for u in active_users
        ]
        return response.Response(data, status=status.HTTP_200_OK)


class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        res = super().post(request, *args, **kwargs)
        if res.status_code == status.HTTP_200_OK:
            user_data = res.data.get('user') or {}
            user_id = user_data.get('id')
            user_obj = CustomUser.objects.filter(id=user_id).first() if user_id else None
            if user_obj:
                record_audit_log(user_obj, 'Signed in successfully', 'User', user_obj.id)
        return res


class ChangePasswordView(views.APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        serializer = ChangePasswordSerializer(data=request.data)
        if serializer.is_valid():
            user = request.user
            if not user.check_password(serializer.validated_data['current_password']):
                return response.Response(
                    {"detail": "Incorrect current password."},
                    status=status.HTTP_400_BAD_REQUEST
                )
            user.set_password(serializer.validated_data['new_password'])
            user.is_first_login = False
            user.save()
            record_audit_log(user, 'Changed account password', 'User', user.id)
            return response.Response(
                {"detail": "Password changed successfully."},
                status=status.HTTP_200_OK
            )
        return response.Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UserViewSet(viewsets.ModelViewSet):
    queryset = CustomUser.objects.select_related(
        'designation', 'staff_profile', 'staff_profile__designation'
    ).all().order_by('username')
    serializer_class = UserSerializer
    permission_classes = [IsOwner]

    def get_queryset(self):
        # Allow users to fetch their own profile even if they aren't Owner
        user = self.request.user
        qs = super().get_queryset()
        if user.role != 'OWNER':
            return qs.filter(id=user.id)
        return qs

    def perform_create(self, serializer):
        created = serializer.save()
        record_audit_log(
            self.request.user,
            f"Created user account: {created.name or created.username} ({created.designation_name})",
            'User',
            created.id,
        )

    def perform_update(self, serializer):
        target = serializer.instance
        if target.role == 'OWNER' and not self.request.user.is_superuser:
            raise PermissionDenied("Owner accounts can only be modified by Super Admin in Django Admin.")
        old_active = target.is_active
        updated = serializer.save()
        if old_active != updated.is_active:
            verb = 'Activated' if updated.is_active else 'Deactivated'
            msg = f"{verb} user account: {updated.name or updated.username}"
        else:
            msg = f"Updated user account: {updated.name or updated.username} ({updated.designation_name})"
        record_audit_log(self.request.user, msg, 'User', updated.id)

    def perform_destroy(self, instance):
        if instance.role == 'OWNER' and not self.request.user.is_superuser:
            raise PermissionDenied("Owner accounts can only be deleted by Super Admin in Django Admin.")
        uid = instance.id
        label = instance.name or instance.username
        instance.delete()
        record_audit_log(self.request.user, f"Deleted user account: {label}", 'User', uid)
