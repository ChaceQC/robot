from __future__ import annotations

from plugins.ai_talk.services.tool_registry import ToolContext, ToolResult
from plugins.gpt_image.services.generation import GenerationError
from plugins.gpt_image.services.image_inputs import ImageInputError


def _generate(context: ToolContext, prompt: str, image_ids: tuple[str, ...], regenerate: bool) -> ToolResult:
    if context.image_service is None or not context.image_settings.image_generation_enabled:
        return ToolResult.failure("image_generation_disabled", "AI 对话内生图尚未启用；独立 #gpt 入口仍按原配置提供服务。")
    if any(image_id not in context.image_ids for image_id in image_ids):
        return ToolResult.failure("image_access_denied", "请只选择当前对话明确提供的图片引用；有歧义时先询问用户。")
    try:
        result = context.image_service.generate(
            prompt=prompt, image_ids=image_ids, user_id=context.user_id, run_id=context.run_id,
            request_key=context.call_key, settings=context.image_settings,
            cancel_event=context.cancel_event, deadline=context.deadline, regenerate=regenerate,
        )
    except GenerationError as exc:
        return ToolResult(False, {"message": str(exc), "operation_id": exc.operation_id}, exc.code)
    except ImageInputError as exc:
        return ToolResult.failure("image_unavailable", str(exc))
    return ToolResult(True, {
        "operation_id": result.operation_id, "reused": result.reused,
        "generation_status": "completed", "delivery_status": "pending",
        "message": "图片已保存，回复结束后统一投递。重发已有结果不会重新生成或计次。",
    }, images=result.image_ids)


def generate_image(context: ToolContext, *, prompt: str, regenerate: bool) -> ToolResult:
    return _generate(context, prompt, (), regenerate)


def edit_image(context: ToolContext, *, prompt: str, image_ids: list[str], regenerate: bool) -> ToolResult:
    return _generate(context, prompt, tuple(image_ids), regenerate)
