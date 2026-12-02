from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.billing.selectors import has_active_plan, in_grace

PHONE_REQUIRED = "Verify your phone number to continue."
PLAN_REQUIRED = "An active plan is required."


class HasActivePlan(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False
        profile = user.profile
        if not has_active_plan(profile) and not (request.method in SAFE_METHODS and in_grace(profile)):
            self.message = PLAN_REQUIRED
            return False
        if not profile.phone_verified:
            self.message = PHONE_REQUIRED
            return False
        return True
