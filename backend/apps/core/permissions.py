from rest_framework.permissions import BasePermission


class IsActiveAccount(BasePermission):
    message = "Sign in to continue."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active)


class IsStaffUser(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and user.is_staff)


class IsOwnerOf(BasePermission):
    def owner_of(self, obj):
        raise NotImplementedError

    def has_object_permission(self, request, view, obj):
        return self.owner_of(obj) == request.user.profile


def has_role(account, role: str) -> bool:
    return bool(account and account.is_active and account.groups.filter(name=role).exists())
