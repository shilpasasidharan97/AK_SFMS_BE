from rest_framework import viewsets, status, response, views
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.views import TokenObtainPairView
from .models import CustomUser
from .serializers import UserSerializer, ChangePasswordSerializer, CustomTokenObtainPairSerializer
from .permissions import IsOwner, IsManager


class AssigneeListView(views.APIView):
    """
    Lightweight read-only list of active users from DB for Note/Task assignment.
    Accessible to Owner and Manager roles.
    """
    permission_classes = [IsManager]

    def get(self, request, *args, **kwargs):
        active_users = CustomUser.objects.filter(is_active=True).exclude(role='DEFAULT').order_by('name', 'username')
        data = [
            {
                'id': str(u.id),
                'username': u.username,
                'name': u.name or u.username,
                'role': u.role,
            }
            for u in active_users
        ]
        return response.Response(data, status=status.HTTP_200_OK)

class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer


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
            return response.Response(
                {"detail": "Password changed successfully."},
                status=status.HTTP_200_OK
            )
        return response.Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UserViewSet(viewsets.ModelViewSet):
    queryset = CustomUser.objects.all().order_by('username')
    serializer_class = UserSerializer
    permission_classes = [IsOwner]

    def get_queryset(self):
        # Allow users to fetch their own profile even if they aren't Owner
        user = self.request.user
        if user.role != 'OWNER':
            return CustomUser.objects.filter(id=user.id)
        return super().get_queryset()
