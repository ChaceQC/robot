from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_classes
from plugins.core_permissions.features.admin import AdminManagementFeature
from plugins.core_permissions.features.group_lists import GroupAccessListFeature
from plugins.core_permissions.features.menu import PermissionMenuFeature
from plugins.core_permissions.features.modes import AccessModeFeature
from plugins.core_permissions.features.user_lists import UserAccessListFeature


FEATURES = [
    PermissionMenuFeature,
    AdminManagementFeature,
    AccessModeFeature,
    GroupAccessListFeature,
    UserAccessListFeature,
]


setup = setup_feature_classes(FEATURES)
