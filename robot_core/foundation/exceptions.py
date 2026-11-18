class ErrorType:
    # 异常类型常量
    Connect_Error = 1       # 连接错误
    Args_Error = 2          # 参数错误
    None_Data_Error = 3     # 空数据错误
    Get_Msg_ID_Error = 4    # 获取消息ID错误


class CaptExceptions(Exception):
    """自定义异常类，封装异常类型、代码和消息"""

    def __init__(self, ep_code: int, ep_message: str | dict):
        """
        初始化异常实例
        :param ep_code: 异常代码，对应ErrorType中的常量
        :param ep_message: 异常信息，支持字符串或字典
        """
        self.__ep_code = ep_code
        self.__ep_type = self.__get_error_str(ep_code)
        self.__ep_message = ep_message

        ep_dict = \
            {
                "ep_type": self.__ep_type,
                "ep_code": self.__ep_code,
                "ep_message": self.__ep_message
            }

        super().__init__(ep_dict)

    @staticmethod
    def __get_error_str(ep_code: int) -> str:
        """将错误代码转换为可读的错误类型字符串"""
        error_mapping = \
            {
                ErrorType.Connect_Error: "Connect_Error",
                ErrorType.Args_Error: "Args_Error",
                ErrorType.None_Data_Error: "None_Data_Error",
                ErrorType.Get_Msg_ID_Error: "Get_Msg_ID_Error",
            }
        return error_mapping.get(ep_code, "未知错误")

    @classmethod
    def out_ep(cls, ep_code: int, ep_message: str | dict) -> 'CaptExceptions':
        """工厂方法，创建并返回异常实例"""
        return cls(ep_code, ep_message)

    @property
    def ep_type(self) -> str:
        """返回异常类型字符串"""
        return self.__ep_type

    @property
    def ep_code(self) -> int:
        """返回异常代码"""
        return self.__ep_code

    @property
    def ep_message(self) -> str | dict:
        """返回异常信息"""
        return self.__ep_message
