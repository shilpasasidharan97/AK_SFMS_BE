from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from .models import CustomUser

class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    staff_profile_id = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = ['id', 'username', 'email', 'name', 'role', 'is_active', 'is_first_login', 'password', 'staff_profile_id']
        read_only_fields = ['id', 'is_first_login']

    def get_staff_profile_id(self, obj):
        staff_profile = getattr(obj, 'staff_profile', None)
        return str(staff_profile.id) if staff_profile else None

    def create(self, validated_data):
        password = validated_data.pop('password', None)
        user = CustomUser.objects.create(**validated_data)
        if password:
            user.set_password(password)
        else:
            # Set default password: name in lowercase + 1234
            default_pass = f"{user.name.lower()}1234" if user.name else "user1234"
            user.set_password(default_pass)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
            instance.is_first_login = False
        instance.save()
        return instance


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True)


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        # Add custom claims
        token['username'] = user.username
        token['email'] = user.email
        token['role'] = user.role
        token['name'] = user.name
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        # Add user detail object to return response
        staff_profile = getattr(self.user, 'staff_profile', None)
        data['user'] = {
            'id': str(self.user.id),
            'username': self.user.username,
            'email': self.user.email,
            'name': self.user.name,
            'role': self.user.role,
            'is_active': self.user.is_active,
            'is_first_login': self.user.is_first_login,
            'staff_profile_id': str(staff_profile.id) if staff_profile else None
        }
        return data
