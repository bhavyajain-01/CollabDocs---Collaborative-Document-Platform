from rest_framework.permissions import BasePermission, SAFE_METHODS
from .models import User, Workspace, WorkspaceMember


def profile_for(request):
    if not request.user or not request.user.is_authenticated:
        return None
    if request.user.is_staff or request.user.is_superuser:
        return None
    return User.objects.filter(auth_user=request.user).first()


def role_for(profile, workspace):
    if profile is None:
        return None
    return WorkspaceMember.objects.filter(user=profile, workspace=workspace).values_list("role", flat=True).first()


class WorkspaceRolePermission(BasePermission):
    """Workspace-aware authorization: viewers read; editors write content; admins manage membership/settings."""
    message = "You do not have the required role in this workspace."

    def has_permission(self, request, view):
        if request.user.is_staff or request.user.is_superuser:
            return True
        return profile_for(request) is not None

    def has_object_permission(self, request, view, obj):
        if request.user.is_staff or request.user.is_superuser:
            return True
        profile = profile_for(request)
        if profile is None:
            return False
        workspace = obj if isinstance(obj, Workspace) else getattr(obj, "workspace", None)
        if workspace is None and hasattr(obj, "document"):
            workspace = obj.document.workspace
        if workspace is None and hasattr(obj, "documents"):
            workspace_ids = obj.documents.values_list("workspace_id", flat=True).distinct()
            roles = WorkspaceMember.objects.filter(user=profile, workspace_id__in=workspace_ids).values_list("role", flat=True)
            return bool(roles) and (request.method in SAFE_METHODS or any(r in ("admin", "editor") for r in roles))
        if workspace is None:
            if hasattr(obj, "owned_workspaces"):
                return obj.pk == profile.pk
            return False
        role = role_for(profile, workspace)
        if role is None:
            return False
        action = getattr(view, "action", "")
        if request.method in SAFE_METHODS:
            return True
        if action in ("members",) or view.basename == "workspace" and action in ("update", "partial_update", "destroy"):
            return role == "admin"
        return role in ("admin", "editor")
