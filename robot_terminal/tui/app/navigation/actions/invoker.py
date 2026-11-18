from __future__ import annotations


class RuntimeNavigationActionInvoker:
    """RobotTui runtime navigation action 调用器。"""

    @staticmethod
    def next_view(app: object) -> None:
        app.apply_navigation_action_result(app.services.navigation_actions.next_view(app.navigation_state()))

    @staticmethod
    def plugins(app: object) -> None:
        app.apply_navigation_action_result(app.services.navigation_actions.plugins(app.navigation_state()))

    @staticmethod
    def plugin_features(app: object) -> None:
        app.apply_navigation_action_result(app.services.navigation_actions.plugin_features(app.navigation_state()))

    @staticmethod
    def logs_message(app: object) -> None:
        app.apply_navigation_action_result(app.services.navigation_actions.logs_message(app.navigation_state()))

    @staticmethod
    def logs_command(app: object) -> None:
        app.apply_navigation_action_result(app.services.navigation_actions.logs_command(app.navigation_state()))

    @staticmethod
    def logs_all(app: object) -> None:
        app.apply_navigation_action_result(app.services.navigation_actions.logs_all(app.navigation_state()))
