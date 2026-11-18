from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.core_group_admin.cards import locked_card, modify_locked_card
from plugins.core_group_admin.interactions import join_time, poke
from plugins.core_group_admin.moderation import (
    ban_group_member,
    kick_group_member,
    list_baned_group_member,
    unban_all_group_member,
    unban_group_member,
)
from plugins.core_group_admin.roles import set_group_admin, unset_group_admin
from plugins.core_group_admin.titles import (
    add_baned_title,
    baned_title_list,
    delete_baned_title,
    set_group_title,
    set_member_title,
)


FEATURES = [
    ban_group_member,
    unban_group_member,
    list_baned_group_member,
    unban_all_group_member,
    kick_group_member,
    join_time,
    poke,
    locked_card,
    modify_locked_card,
    baned_title_list,
    add_baned_title,
    delete_baned_title,
    set_group_title,
    set_member_title,
    set_group_admin,
    unset_group_admin,
]


setup = setup_feature_modules(FEATURES)
