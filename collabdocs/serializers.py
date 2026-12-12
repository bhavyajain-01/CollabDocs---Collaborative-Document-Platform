from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import serializers

from .models import (
    AuditLog,
    Comment,
    Document,
    DocumentVersion,
    Tag,
    User,
    Workspace,
    WorkspaceMember,
)


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "first_name",
            "last_name",
            "full_name",
            "email",
            "phone",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_full_name(self, obj):
        return f"{obj.first_name} {obj.last_name}".strip()

    def validate_phone(self, value):
        cleaned = value.strip()
        digits_only = cleaned.lstrip("+")
        if not digits_only.isdigit() or len(digits_only) < 7 or len(cleaned) > 15:
            raise serializers.ValidationError(
                "Enter a valid phone number between 7 and 15 characters."
            )
        return cleaned


class WorkspaceSerializer(serializers.ModelSerializer):
    member_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Workspace
        fields = [
            "id",
            "name",
            "owner",
            "is_active",
            "member_count",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Workspace name cannot be blank.")
        return value.strip()


class WorkspaceMemberSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = WorkspaceMember
        fields = [
            "id",
            "workspace",
            "user",
            "user_email",
            "user_full_name",
            "role",
            "joined_at",
        ]
        read_only_fields = ["id", "workspace", "joined_at"]

    def get_user_full_name(self, obj):
        return f"{obj.user.first_name} {obj.user.last_name}".strip()

    def validate_role(self, value):
        if value not in WorkspaceMember.Role.values:
            raise serializers.ValidationError(
                f"Invalid role '{value}'. Choose from: {', '.join(WorkspaceMember.Role.values)}."
            )
        return value


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ["id", "name", "documents"]
        read_only_fields = ["id"]

    def validate_name(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Tag name cannot be blank.")
        return cleaned


class DocumentSerializer(serializers.ModelSerializer):
    tags = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Tag.objects.all(),
        required=False,
    )

    class Meta:
        model = Document
        fields = [
            "id",
            "title",
            "content",
            "workspace",
            "created_by",
            "status",
            "tags",
            "updated_at",
        ]
        read_only_fields = ["id", "updated_at"]

    def validate_title(self, value):
        if not value.strip():
            raise serializers.ValidationError("Document title cannot be blank.")
        return value.strip()

    def validate_status(self, value):
        if value not in Document.Status.values:
            raise serializers.ValidationError(
                f"Invalid status '{value}'. Choose from: {', '.join(Document.Status.values)}."
            )
        return value


class DocumentVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentVersion
        fields = [
            "id",
            "document",
            "content",
            "version_number",
            "saved_by",
            "saved_at",
        ]
        read_only_fields = ["id", "version_number", "saved_at"]


class CommentSerializer(serializers.ModelSerializer):
    replies = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Comment
        fields = [
            "id",
            "document",
            "author",
            "content",
            "parent",
            "replies",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_replies(self, obj):
        qs = obj.replies.select_related("author").order_by("created_at")
        return CommentSerializer(qs, many=True).data

    def validate_content(self, value):
        if not value.strip():
            raise serializers.ValidationError("Comment content cannot be blank.")
        return value.strip()

    def validate(self, attrs):
        parent = attrs.get("parent")
        document = attrs.get("document") or getattr(self.instance, "document", None)
        if parent and document and parent.document_id != document.id:
            raise serializers.ValidationError(
                {"parent": "Parent comment must belong to the same document."}
            )
        return attrs


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = [
            "id",
            "actor",
            "action",
            "model_name",
            "object_id",
            "timestamp",
        ]
        read_only_fields = ["id", "timestamp"]

class RegistrationSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=50)
    last_name = serializers.CharField(max_length=50)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=15)
    password = serializers.CharField(write_only=True, min_length=8, trim_whitespace=False)

    def validate_phone(self, value):
        cleaned = value.strip()
        digits = cleaned.lstrip("+")
        if not digits.isdigit() or len(digits) < 7 or len(cleaned) > 15:
            raise serializers.ValidationError("Enter a valid phone number between 7 and 15 characters.")
        if User.objects.filter(phone=cleaned).exists():
            raise serializers.ValidationError("This phone number is already registered.")
        return cleaned

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("This email already has a CollabDocs profile.")
        AuthUser = get_user_model()
        if AuthUser.objects.filter(username__iexact=value).exists() or AuthUser.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def create(self, validated_data):
        AuthUser = get_user_model()
        password = validated_data.pop("password")
        email = validated_data["email"]
        with transaction.atomic():
            auth_user = AuthUser.objects.create_user(
                username=email, email=email, password=password,
                first_name=validated_data["first_name"],
                last_name=validated_data["last_name"],
            )
            profile = User.objects.create(auth_user=auth_user, **validated_data)
        return profile
