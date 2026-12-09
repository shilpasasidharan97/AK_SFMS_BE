from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from defaults.models import Designation
from .models import CustomUser
from .utils import generate_default_password


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    designation = serializers.PrimaryKeyRelatedField(
        queryset=Designation.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    designation_name = serializers.SerializerMethodField()
    staff_profile_id = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = [
            'id',
            'username',
            'email',
            'name',
            'role',
            'designation',
            'designation_name',
            'is_active',
            'is_first_login',
            'is_superuser',
            'password',
            'staff_profile_id',
        ]
        read_only_fields = ['id', 'is_first_login', 'is_superuser', 'designation_name', 'staff_profile_id']
        extra_kwargs = {
            'role': {'required': False},
        }

    def get_designation_name(self, obj):
        return obj.designation_name

    def get_staff_profile_id(self, obj):
        staff_profile = getattr(obj, 'staff_profile', None)
        return str(staff_profile.id) if staff_profile else None

    def validate_email(self, value):
        cleaned = (value or '').strip()
        if not cleaned:
            return None
        qs = CustomUser.objects.filter(email__iexact=cleaned)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return cleaned

    def validate(self, attrs):
        request = self.context.get('request')
        actor = getattr(request, 'user', None)
        is_super = bool(actor and actor.is_superuser)

        requested_role = attrs.get('role')
        designation = attrs.get('designation')

        # Only Super Admin can register or promote Owner accounts via Django Admin
        if requested_role == 'OWNER' and not is_super:
            raise PermissionDenied("Only Super Admin can register or promote Owner accounts via Django Admin.")

        # Derive role automatically from Designation when provided (for non-owners)
        if designation is not None:
            attrs['role'] = designation.default_role
        elif self.instance is None:
            # Creating a new user without designation: require valid non-owner role or designation
            if not requested_role:
                raise serializers.ValidationError({"designation": "Please select a designation."})

        return attrs

    def create(self, validated_data):
        password = (validated_data.pop('password', None) or '').strip()
        if not validated_data.get('email'):
            validated_data['email'] = None
        user = CustomUser.objects.create(**validated_data)
        if password:
            user.set_password(password)
        else:
            # Auto-generate initial password (<first_name>12345), stored ONLY as one-way PBKDF2 hash
            user.set_password(generate_default_password(user.name or user.username))
        user.save()
        return user

    def update(self, instance, validated_data):
        password = (validated_data.pop('password', None) or '').strip()
        if 'email' in validated_data and not validated_data['email']:
            validated_data['email'] = None
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
            instance.is_first_login = False
        instance.save()
        return instance


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True, min_length=6)


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        # Add custom claims
        token['username'] = user.username
        token['email'] = user.email
        token['role'] = user.role
        token['designation_name'] = user.designation_name
        token['name'] = user.name
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        staff_profile = getattr(self.user, 'staff_profile', None)
        data['user'] = {
            'id': str(self.user.id),
            'username': self.user.username,
            'email': self.user.email,
            'name': self.user.name,
            'role': self.user.role,
            'designation': str(self.user.designation_id) if self.user.designation_id else None,
            'designation_name': self.user.designation_name,
            'is_active': self.user.is_active,
            'is_first_login': self.user.is_first_login,
            'is_superuser': self.user.is_superuser,
            'staff_profile_id': str(staff_profile.id) if staff_profile else None,
        }
        return data
