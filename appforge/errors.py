"""AppForge 的异常类型。"""


class AppForgeError(Exception):
    """所有可预期错误的基类。"""


class ConfigError(AppForgeError):
    """配置读取或保存失败。"""


class ApiError(AppForgeError):
    """DeepSeek API 调用失败。"""

    def __init__(self, message, status=None, retryable=False, body=""):
        super().__init__(message)
        self.status = status
        self.retryable = retryable
        self.body = body or ""


class ToolError(AppForgeError):
    """工具执行失败。"""


class ValidationError(AppForgeError):
    """项目校验失败。"""


class BuildError(AppForgeError):
    """APK 构建失败。"""


class MaterialError(AppForgeError):
    """material 资料过大、不可读或无法发送。"""


class AgentError(AppForgeError):
    """Agent 运行失败。"""
