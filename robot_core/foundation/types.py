

class Type:
    """
    类型工具类
    """
    class Post:
        """
        推送类型
        """
        message = {"message": True, "message_sent": False}
        notice = "notice"
        request = "request"
        meta_event = "meta_event"

    class Msg:
        """
        消息类型
        """
        at = "at"
        face = "face"
        file = "file"
        forward = "forward"
        image = "image"
        json = "json"
        music = "music"
        node = "node"
        record = "record"
        reply = "reply"
        text = "text"
        xml = "xml"
        poke = "poke"
        video = "video"

    class MsgAttr:
        """
        消息属性
        """
        private = "private"
        group = "group"

    class Role:
        """
        群成员角色
        """
        owner = "owner"
        admin = "admin"
        member = "member"

    class Notice:
        """通知类型"""
        group_increase = "group_increase"
        group_decrease = "group_decrease"
        notify = "notify"
        group_recall = "group_recall"
        friend_recall = "friend_recall"

        class GroupIncrease:
            approve = "approve"
            invite = "invite"

        class GroupDecrease:
            leave = "leave"
            kick = "kick"

        class Notify:
            profile_like = "profile_like"
            input_status = "input_status"
            poke = "poke"

    class Request:
        """
        请求类型
        """
        friend = "friend"
        group = "group"
