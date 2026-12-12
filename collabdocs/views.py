from datetime import datetime, time

from django.core.exceptions import ObjectDoesNotExist
from django.contrib.auth import authenticate, get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes, authentication_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.mixins import ListModelMixin, RetrieveModelMixin
from rest_framework.response import Response

from .permissions import WorkspaceRolePermission, profile_for, role_for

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
from .serializers import (
    AuditLogSerializer,
    CommentSerializer,
    DocumentSerializer,
    DocumentVersionSerializer,
    TagSerializer,
    UserSerializer,
    WorkspaceMemberSerializer,
    WorkspaceSerializer,
    RegistrationSerializer,
)


def _parse_date_bound(raw_value, is_end=False):
    if not raw_value:
        return None
    dt = parse_datetime(raw_value)
    if dt is not None:
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone.get_current_timezone())
        return dt
    d = parse_date(raw_value)
    if d is not None:
        bound_time = time.max if is_end else time.min
        dt = datetime.combine(d, bound_time)
        return timezone.make_aware(dt, timezone.get_current_timezone())
    return None


class UserViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    queryset = User.objects.all().order_by("-created_at")
    serializer_class = UserSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid user payload.", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            with transaction.atomic():
                self.perform_create(serializer)
        except IntegrityError as exc:
            return Response(
                {"error": "User with this email or phone already exists.", "details": str(exc)},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def retrieve(self, request, *args, **kwargs):
        try:
            user = User.objects.get(pk=kwargs.get("pk"))
        except User.DoesNotExist:
            return Response(
                {"error": "User not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(self.get_serializer(user).data, status=status.HTTP_200_OK)


class WorkspaceViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, WorkspaceRolePermission]
    serializer_class = WorkspaceSerializer

    def get_queryset(self):
        # 1st endpoint using annotate() + Count() + select_related()
        qs = (
            Workspace.objects.select_related("owner")
            .annotate(member_count=Count("memberships", distinct=True))
            .order_by("-created_at")
        )
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            profile = profile_for(self.request)
            return qs.filter(memberships__user=profile).distinct() if profile else qs.none()
        return qs

    def retrieve(self, request, *args, **kwargs):
        try:
            workspace = self.get_queryset().get(pk=kwargs.get("pk"))
        except Workspace.DoesNotExist:
            return Response(
                {"error": "Workspace not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(self.get_serializer(workspace).data, status=status.HTTP_200_OK)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid workspace payload.", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        requester_profile = profile_for(request)
        if requester_profile is not None and serializer.validated_data.get("owner") != requester_profile:
            return Response({"error": "You can create a workspace only for your own linked profile."}, status=status.HTTP_403_FORBIDDEN)

        try:
            with transaction.atomic():
                workspace = serializer.save()
                WorkspaceMember.objects.create(
                    workspace=workspace,
                    user=workspace.owner,
                    role=WorkspaceMember.Role.ADMIN,
                )
        except IntegrityError as exc:
            return Response(
                {"error": "Could not create workspace due to a conflict.", "details": str(exc)},
                status=status.HTTP_409_CONFLICT,
            )

        workspace_with_count = self.get_queryset().get(pk=workspace.pk)
        return Response(
            self.get_serializer(workspace_with_count).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get", "post"], url_path="members")
    def members(self, request, pk=None):
        try:
            workspace = self.get_object()
        except ObjectDoesNotExist:
            return Response(
                {"error": "Workspace not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if request.method == "GET":
            memberships = (
                WorkspaceMember.objects.filter(workspace=workspace)
                .select_related("user", "workspace")
                .order_by("joined_at")
            )
            serializer = WorkspaceMemberSerializer(memberships, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)

        # POST /api/workspaces/{id}/members/
        serializer = WorkspaceMemberSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid workspace member payload.", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                membership = serializer.save(workspace=workspace)
        except IntegrityError:
            return Response(
                {"error": "This user is already a member of the workspace."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            WorkspaceMemberSerializer(membership).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"], url_path="summary")
    def summary(self, request, pk=None):
        try:
            workspace = self.get_object()
        except ObjectDoesNotExist:
            return Response(
                {"error": "Workspace not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # 2nd endpoint using annotate() + Count()
        summary_qs = Workspace.objects.filter(pk=workspace.pk).annotate(
            doc_count=Count("documents", distinct=True),
            member_count=Count("memberships", distinct=True),
            total_comments=Count("documents__comments", distinct=True),
        )
        summary_data = summary_qs.values(
            "id", "name", "doc_count", "member_count", "total_comments"
        ).first()
        return Response(summary_data, status=status.HTTP_200_OK)


class DocumentViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, WorkspaceRolePermission]
    queryset = Document.objects.all().order_by("-updated_at")
    serializer_class = DocumentSerializer

    def get_queryset(self):
        queryset = Document.objects.select_related(
            "workspace", "workspace__owner", "created_by"
        ).prefetch_related("tags")

        workspace_id = self.request.query_params.get("workspace")
        doc_status = self.request.query_params.get("status")
        tag_name = self.request.query_params.get("tag")
        search_query = self.request.query_params.get("search") or self.request.query_params.get("title")

        if workspace_id:
            queryset = queryset.filter(workspace_id=workspace_id)
        if doc_status:
            queryset = queryset.filter(status=doc_status)
        if tag_name:
            queryset = queryset.filter(tags__name__icontains=tag_name)
        if search_query:
            # Q objects for OR filtering across title and content
            queryset = queryset.filter(
                Q(title__icontains=search_query) | Q(content__icontains=search_query)
            )

        if not (self.request.user.is_staff or self.request.user.is_superuser):
            profile = profile_for(self.request)
            queryset = queryset.filter(workspace__memberships__user=profile) if profile else queryset.none()
        return queryset.distinct().order_by("-updated_at")

    def retrieve(self, request, *args, **kwargs):
        try:
            doc = self.get_queryset().get(pk=kwargs.get("pk"))
        except Document.DoesNotExist:
            return Response(
                {"error": "Document not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(self.get_serializer(doc).data, status=status.HTTP_200_OK)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid document payload.", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        target_workspace = serializer.validated_data.get("workspace")
        if not (request.user.is_staff or request.user.is_superuser):
            profile = profile_for(request)
            role = role_for(profile, target_workspace) if profile else None
            if role not in (WorkspaceMember.Role.ADMIN, WorkspaceMember.Role.EDITOR):
                return Response({"error": "Only workspace admins and editors can create documents."}, status=status.HTTP_403_FORBIDDEN)

        try:
            with transaction.atomic():
                document = serializer.save()
                next_version = document.versions.count() + 1
                DocumentVersion.objects.create(
                    document=document,
                    content=document.content,
                    version_number=next_version,
                    saved_by=document.created_by,
                )
        except IntegrityError as exc:
            return Response(
                {"error": "Could not create document.", "details": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            self.get_serializer(document).data,
            status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        try:
            instance = self.get_object()
        except ObjectDoesNotExist:
            return Response(
                {"error": "Document not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid document update payload.", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                document = serializer.save()
                next_version = document.versions.count() + 1
                DocumentVersion.objects.create(
                    document=document,
                    content=document.content,
                    version_number=next_version,
                    saved_by=document.created_by,
                )
        except IntegrityError as exc:
            return Response(
                {"error": "Could not update document.", "details": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            self.get_serializer(document).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["get"], url_path="versions")
    def versions(self, request, pk=None):
        try:
            document = self.get_object()
        except ObjectDoesNotExist:
            return Response(
                {"error": "Document not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        version_qs = (
            DocumentVersion.objects.filter(document=document)
            .select_related("document", "saved_by")
            .order_by("version_number")
        )
        serializer = DocumentVersionSerializer(version_qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="stats")
    def stats(self, request, pk=None):
        try:
            document = self.get_object()
        except ObjectDoesNotExist:
            return Response(
                {"error": "Document not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # 3rd endpoint using aggregate() + Count()
        aggregates = Document.objects.filter(pk=document.pk).aggregate(
            version_count=Count("versions", distinct=True),
            comment_count=Count("comments", distinct=True),
        )
        contributor_ids = list(
            DocumentVersion.objects.filter(document=document)
            .exclude(saved_by__isnull=True)
            .values_list("saved_by_id", flat=True)
            .distinct()
        )

        return Response(
            {
                "document_id": str(document.id),
                "version_count": aggregates["version_count"],
                "comment_count": aggregates["comment_count"],
                "contributor_count": len(contributor_ids),
                "contributor_ids": [str(uid) for uid in contributor_ids],
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="tags")
    def add_tags(self, request, pk=None):
        try:
            document = self.get_object()
        except ObjectDoesNotExist:
            return Response(
                {"error": "Document not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        raw_tag_ids = request.data.get("tags") or request.data.get("tag_ids")
        if not raw_tag_ids or not isinstance(raw_tag_ids, list):
            return Response(
                {"error": "Provide a non-empty list of tag IDs under 'tags'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        found_tag_ids = list(
            Tag.objects.filter(pk__in=raw_tag_ids).values_list("id", flat=True)
        )
        if not found_tag_ids:
            return Response(
                {"error": "No valid tags found for the provided IDs."},
                status=status.HTTP_404_NOT_FOUND,
            )

        with transaction.atomic():
            document.tags.add(*found_tag_ids)

        return Response(
            self.get_serializer(document).data,
            status=status.HTTP_200_OK,
        )


class CommentViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, WorkspaceRolePermission]
    serializer_class = CommentSerializer

    def get_queryset(self):
        qs = (
            Comment.objects.select_related("document", "author", "parent")
            .prefetch_related("replies__author")
            .order_by("created_at")
        )
        document_id = self.request.query_params.get("document")
        if document_id:
            qs = qs.filter(document_id=document_id, parent__isnull=True)
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            profile = profile_for(self.request)
            qs = qs.filter(document__workspace__memberships__user=profile) if profile else qs.none()
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid comment payload.", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        target_document = serializer.validated_data.get("document")
        if not (request.user.is_staff or request.user.is_superuser):
            profile = profile_for(request)
            role = role_for(profile, target_document.workspace) if profile else None
            if role not in (WorkspaceMember.Role.ADMIN, WorkspaceMember.Role.EDITOR):
                return Response({"error": "Only workspace admins and editors can comment."}, status=status.HTTP_403_FORBIDDEN)
        try:
            with transaction.atomic():
                self.perform_create(serializer)
        except IntegrityError as exc:
            return Response(
                {"error": "Could not create comment.", "details": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class TagViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, WorkspaceRolePermission]
    serializer_class = TagSerializer

    def get_queryset(self):
        qs = Tag.objects.all().order_by("name")
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            profile = profile_for(self.request)
            qs = qs.filter(documents__workspace__memberships__user=profile).distinct() if profile else qs.none()
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid tag payload.", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            with transaction.atomic():
                self.perform_create(serializer)
        except IntegrityError:
            return Response(
                {"error": "A tag with this name already exists."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class AuditLogViewSet(ListModelMixin, RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        qs = AuditLog.objects.select_related("actor").order_by("-timestamp")
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            profile = profile_for(self.request)
            if profile is None:
                return qs.none()
            visible_document_ids = Document.objects.filter(
                workspace__memberships__user=profile
            ).values_list("id", flat=True)
            qs = qs.filter(model_name="Document", object_id__in=[str(x) for x in visible_document_ids])

        actor_id = self.request.query_params.get("actor")
        start_raw = (
            self.request.query_params.get("start_date")
            or self.request.query_params.get("from")
            or self.request.query_params.get("timestamp__gte")
        )
        end_raw = (
            self.request.query_params.get("end_date")
            or self.request.query_params.get("to")
            or self.request.query_params.get("timestamp__lte")
        )

        if actor_id:
            qs = qs.filter(actor_id=actor_id)

        start_dt = _parse_date_bound(start_raw, is_end=False)
        if start_dt is not None:
            qs = qs.filter(timestamp__gte=start_dt)

        end_dt = _parse_date_bound(end_raw, is_end=True)
        if end_dt is not None:
            qs = qs.filter(timestamp__lte=end_dt)

        return qs

@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def register(request):
    """Create a Django login account and its linked CollabDocs profile."""
    serializer = RegistrationSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({"error": "Invalid registration details.", "details": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
    try:
        profile = serializer.save()
    except IntegrityError:
        return Response({"error": "An account with this email or phone already exists."}, status=status.HTTP_409_CONFLICT)
    return Response(UserSerializer(profile).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def login_check(request):
    """Validate email/password credentials for API clients using HTTP Basic Auth afterwards."""
    email = (request.data.get("email") or "").strip().lower()
    password = request.data.get("password") or ""
    AuthUser = get_user_model()
    try:
        account = AuthUser.objects.get(username__iexact=email)
    except AuthUser.DoesNotExist:
        return Response({"error": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)
    user = authenticate(request, username=account.username, password=password)
    if user is None or not hasattr(user, "collabdocs_profile"):
        return Response({"error": "Invalid email or password, or no CollabDocs profile is linked."}, status=status.HTTP_401_UNAUTHORIZED)
    return Response({"message": "Login credentials verified. Use HTTP Basic Authentication for subsequent API requests.", "email": user.email, "profile": UserSerializer(user.collabdocs_profile).data}, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    profile = User.objects.filter(auth_user=request.user).first()
    if profile is None:
        return Response({"error": "No CollabDocs profile is linked to this login. Register a CollabDocs account first."}, status=status.HTTP_404_NOT_FOUND)
    return Response(UserSerializer(profile).data, status=status.HTTP_200_OK)
