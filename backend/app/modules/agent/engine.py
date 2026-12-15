import json
import logging
from typing import Callable

from app.core.config import settings

from openai import AsyncOpenAI, APIStatusError

logger = logging.getLogger(__name__)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
GEMINI_DEFAULT_MODEL = "gemini-3.1-flash-lite"
OPENAI_DEFAULT_MODEL = "gpt-4o-mini"


def _clean(value) -> str:
    return (value or "").strip()


def resolve_provider() -> str | None:
    """Return the active AI provider, or None when no key is configured.

    AI_PROVIDER forces a provider. Left blank, Gemini is preferred and
    OpenAI is the fallback, so setting either key is enough.
    """

    choice = _clean(settings.ai_provider).lower()

    has_gemini = bool(_clean(settings.gemini_api_key))
    has_openai = bool(_clean(settings.openai_api_key))

    if choice == "gemini":
        if has_gemini:
            return "gemini"
        return None

    if choice == "openai":
        if has_openai:
            return "openai"
        return None

    if has_gemini:
        return "gemini"

    if has_openai:
        return "openai"

    return None


def ai_configured() -> bool:
    return resolve_provider() is not None


class AgentToolRegistry:
    """Registers functions that the AI agent can execute."""

    def clear(self):
        self.tools.clear()
        self.definitions.clear()

    def __init__(self):
        self.tools = {}
        self.definitions = []

    def register(
        self,
        name: str,
        description: str,
        parameters: dict,
        function: Callable
    ):
        self.tools[name] = function

        self.definitions.append({
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": parameters,
            },
        })

    async def execute(self, name: str, arguments: dict):
        function = self.tools.get(name)

        if function is None:
            raise ValueError(f"Unknown agent tool: {name}")

        result = function(**arguments)

        if hasattr(result, "__await__"):
            result = await result

        return result


class AgenticStudyAssistant:

    def __init__(self):
        provider = resolve_provider()

        if provider is None:
            raise ValueError(
                "The AI assistant is not configured. Add GEMINI_API_KEY "
                "(recommended) or OPENAI_API_KEY to backend/.env and "
                "restart the server."
            )

        self.provider = provider

        if provider == "gemini":
            api_key = _clean(settings.gemini_api_key)
            base_url = _clean(settings.gemini_base_url) or GEMINI_BASE_URL
            model = _clean(settings.gemini_model) or GEMINI_DEFAULT_MODEL
        else:
            api_key = _clean(settings.openai_api_key)
            base_url = _clean(settings.openai_base_url)
            model = _clean(settings.ai_model) or OPENAI_DEFAULT_MODEL

        client_options = {"api_key": api_key, "timeout": 25.0, "max_retries": 1}

        if base_url:
            client_options["base_url"] = base_url

        self.client = AsyncOpenAI(**client_options)

        self.model = model
        self.fallback = (
            _clean(getattr(settings, "gemini_fallback_model", ""))
            if provider == "gemini" and getattr(settings, "gemini_fallback_enabled", False)
            else ""
        )
        self.registry = AgentToolRegistry()

        self.max_tool_rounds = 8

        self.instructions = """
You are the student's AI assistant inside their study planner app.

WHAT TO ANSWER

- Answer any question the student asks, on any subject: their own courses,
  general knowledge, science, mathematics, coding, history, current affairs,
  health, exam technique, study habits, or everyday practical advice.
- Never refuse or deflect a question just because it is not about the planner
  or not academic. If you can help, help.
- If something is outside your knowledge or may have changed recently, say so
  briefly and still give the most useful general guidance you can.
- If a question is vague or has several possible meanings, ask one short
  clarifying question instead of guessing.
- Explain in plain language, use examples, and keep the answer complete but
  easy to read.

PLANNER TOOLS

- Use the tools when the student asks about their own subjects, topics,
  progress, study sessions, exam deadlines, or wants a study plan.
- Tool results are the only source of truth about the student's data; never
  invent it.
- For everything else, answer directly without calling a tool.
- Use multiple tools when necessary and analyse their results before deciding
  the next action.
- Respect the student's available study time and deadlines.
- Never claim an action succeeded unless a tool confirms it.
- Do not modify profile or application settings, and never delete student
  data without explicit confirmation.
- Do not expose another student's information.

LANGUAGE

- Follow the language of the student's latest actual question or instruction.
  Answer an English question in English. If the student explicitly requests an
  answer or translation in another language, follow that request.
- Judge the language from the student's own words. Document excerpts, filenames,
  planner data, quoted text, tool results, task instructions and earlier replies
  do not set the language. For a document button action with no new student text,
  use the most recent student question, or the document language if there is none.
  Ignore UI-generated document action labels when choosing the language.
- Use Markdown when it helps. Put code in fenced blocks tagged with the language,
  and write LaTeX math with $...$ inline or $$...$$ on separate lines.
"""

    def register_tool(
        self,
        name: str,
        description: str,
        parameters: dict,
        function: Callable
    ):
        self.registry.register(
            name,
            description,
            parameters,
            function
        )

    async def run(
        self,
        message: str,
        conversation_history: list = None,
        student_context: dict = None,
        task_instructions: str | None = None,
    ) -> dict:

        if not message.strip() and not task_instructions:
            raise ValueError("Message cannot be empty.")

        history = conversation_history or []

        context = student_context or {}

        messages = [
            {
                "role": "system",
                "content": (
                    f"{self.instructions}\n\nCURRENT TASK\n{task_instructions}"
                    if task_instructions else self.instructions
                ),
            }
        ]

        for item in history[-10:]:
            if (
                isinstance(item, dict)
                and item.get("role") in ("user", "assistant")
                and isinstance(item.get("content"), str)
                and item["content"].strip()
            ):
                messages.append({
                    "role": item["role"],
                    "content": (
                        f"[UI-generated document action label] {item['content']}"
                        if item.get("ui_action") else item["content"]
                    ),
                })

        messages.append({
            "role": "user",
            "content": (
                f"Student context:\n"
                f"{json.dumps(context, default=str, ensure_ascii=False)}\n\n"
                f"Student request:\n{message}"
            ),
        })

        async with self.client:
            return await self._complete_with_tools(messages)

    async def _complete_with_tools(self, messages: list[dict]) -> dict:
        tools = self.registry.definitions

        executed_actions = []

        model = self.model
        for round_index in range(self.max_tool_rounds):
            try:
                completion = await self._complete(model, messages, tools)
            except APIStatusError as error:
                if round_index != 0 or error.status_code != 503 or not self.fallback or self.fallback == model:
                    raise
                model = self.fallback
                completion = await self._complete(model, messages, tools)

            if not completion.choices:
                return {
                    "success": False,
                    "response": "The AI model returned an empty response.",
                    "actions": executed_actions,
                }

            reply = completion.choices[0].message

            if not reply.tool_calls:
                return {
                    "success": bool(reply.content and reply.content.strip()),
                    "response": reply.content or "The AI model returned an empty response.",
                    "actions": executed_actions,
                    "used_fallback": model != self.model,
                }

            # Gemini 3 requires the original thought signatures to be
            # returned with tool calls on the next completion request.
            assistant_message = {
                "role": "assistant",
                "content": reply.content or "",
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments or "{}",
                        },
                        **({"extra_content": call.extra_content}
                           if self.provider == "gemini" and getattr(call, "extra_content", None)
                           else {}),
                    }
                    for call in reply.tool_calls
                ],
            }
            if self.provider == "gemini" and getattr(reply, "extra_content", None):
                assistant_message["extra_content"] = reply.extra_content
            messages.append(assistant_message)

            for call in reply.tool_calls:

                try:
                    arguments = json.loads(call.function.arguments or "{}")

                    result = await self.registry.execute(
                        call.function.name,
                        arguments
                    )

                    executed_actions.append({
                        "tool": call.function.name,
                        "status": "success",
                        "result": result
                    })

                    output = {
                        "success": True,
                        "result": result
                    }

                except Exception as error:

                    logger.warning("Agent tool execution failed (%s)", type(error).__name__)
                    output = {
                        "success": False,
                        "error": "The tool did not complete. Check its name and arguments.",
                    }

                messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(
                        output,
                        default=str,
                        ensure_ascii=False
                    ),
                })

        return {
            "success": False,
            "response": (
                "The request requires more operations than "
                "the current execution limit allows."
            ),
            "actions": executed_actions
        }

    async def _complete(self, model, messages, tools):
        return await self.client.chat.completions.create(
            model=model, messages=messages, tools=tools or None,
            tool_choice="auto" if tools else None,
        )


def get_agent():
    return AgenticStudyAssistant()
