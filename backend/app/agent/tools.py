import json
import logging
import re
from time import perf_counter
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from openai import APITimeoutError, OpenAIError
from openai.types.responses import ResponseFunctionToolCall
from pydantic import ValidationError

from app.agent import store
from app.agent.responses import DraftUnavailable, parse_resume
from app.agent.store import Entry, FailureCode, ToolReceipt
from app.api.schemas import ChatRequest
from app.contracts import (
    TOOL_CONTRACTS,
    Contract,
    ParseResumeProfile,
    PreferencePatch,
    RecordFeedback,
    ResumeProfile,
    SaveUserPreference,
    SearchInternships,
    WriteAck,
)
from app.normalize import keys
from app.search import retrieve_with_mode

logger = logging.getLogger(__name__)
REDACTED_RESUME = "[resume withheld]"
RESUME_HEADING = re.compile(
    r"\b(?:resume|résumé|curriculum vitae|skills|education|experience|graduation)\s*:",
    re.IGNORECASE,
)
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", re.IGNORECASE)


def profile_from(receipts: list[ToolReceipt]) -> ResumeProfile | None:
    for receipt in reversed(receipts):
        if receipt.name == "parse_resume_profile" and receipt.status == "ok":
            return ResumeProfile.model_validate(receipt.output)
    return None


def normal_patch(patch: PreferencePatch) -> dict[str, Any]:
    fields = patch.model_dump(exclude_none=True)
    for name in ("skills", "target_roles", "preferred_locations"):
        if name in fields:
            fields[name] = keys(fields[name])
    return fields


class Dispatcher:
    def __init__(
        self,
        conn: sa.Connection,
        user_id: UUID,
        conversation_id: UUID,
        request: ChatRequest,
        entries: list[Entry],
    ) -> None:
        self.conn = conn
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.request = request
        self.calls = {
            receipt.call_id: (entry.id, receipt)
            for entry in entries
            if entry.role == "tool" and entry.turn_id == request.turn_id
            for receipt in entry.receipts
        }

    def receipts(self) -> list[ToolReceipt]:
        return [receipt for _, receipt in self.calls.values()]

    def authorized_patch(self) -> dict[str, Any]:
        profile = (
            profile_from(self.receipts()) if self.request.save_resume_profile else None
        )
        patch = (
            {"skills": profile.skills, "target_roles": profile.target_roles}
            if profile
            else {}
        )
        if self.request.preference_patch:
            requested = normal_patch(self.request.preference_patch)
            texts = [
                requested.get("resume_summary", ""),
                *requested.get("skills", []),
                *requested.get("target_roles", []),
                *requested.get("preferred_locations", []),
            ]
            if not self.copies_resume(texts):
                patch.update(requested)
        return patch

    def copies_resume(self, values: list[str]) -> bool:
        source = self.request.resume_text
        if source is None and (
            RESUME_HEADING.search(self.request.message)
            or any(
                receipt.name == "parse_resume_profile" for receipt in self.receipts()
            )
        ):
            source = self.request.message
        if source is None:
            return False
        document = " ".join(source.casefold().split())
        private_strings = [document, *EMAIL.findall(document)]
        return any(
            part in " ".join(value.casefold().split())
            for value in values
            for part in private_strings
        )

    def prepare(self, call: ResponseFunctionToolCall) -> ToolReceipt:
        contract = TOOL_CONTRACTS.get(call.name)
        receipt = ToolReceipt(
            call_id=call.call_id,
            name=call.name,
            arguments={},
            status="invalid_arguments",
            output=None,
        )
        if contract is None or len(call.arguments) > 1_048_576:
            return receipt
        try:
            args = contract[0].model_validate_json(call.arguments)
        except ValidationError:
            return receipt

        arguments = self.authorized_arguments(args)
        if arguments is None:
            return receipt.model_copy(update={"status": "forbidden"})
        # PostgreSQL text and JSONB reject NUL characters.
        if "\\u0000" in json.dumps(arguments):
            return receipt
        return receipt.model_copy(update={"status": "pending", "arguments": arguments})

    def authorized_arguments(self, args: Contract) -> dict[str, Any] | None:
        if isinstance(args, ParseResumeProfile):
            source = self.request.resume_text or self.request.message
            if " ".join(args.resume_text.split()) not in " ".join(source.split()):
                return None
            return {"resume_text": REDACTED_RESUME}
        if isinstance(args, SaveUserPreference):
            patch = normal_patch(args.preference_patch)
            if args.user_id != self.user_id or patch != self.authorized_patch():
                return None
            args = args.model_copy(
                update={
                    "preference_patch": args.preference_patch.model_copy(update=patch)
                }
            )
        if isinstance(args, RecordFeedback):
            action = self.request.feedback
            if (
                args.user_id != self.user_id
                or not action
                or args.internship_id != action.internship_id
                or args.event_type != action.event_type
            ):
                return None
        if isinstance(args, SearchInternships):
            if self.copies_resume([args.query, *args.locations, *args.skills]):
                return None
            args = args.model_copy(
                update={"locations": keys(args.locations), "skills": keys(args.skills)}
            )
        return args.model_dump(mode="json")

    def accept(self, calls: list[ResponseFunctionToolCall]) -> list[dict[str, Any]]:
        with self.conn.begin():
            for call in calls:
                if call.call_id not in self.calls:
                    receipt = self.prepare(call)
                    entry_id = store.append_message(
                        self.conn,
                        self.conversation_id,
                        self.request.turn_id,
                        "tool",
                        "",
                        [receipt],
                    )
                    self.calls[call.call_id] = (entry_id, receipt)

        outputs = []
        for call in calls:
            receipt = self.dispatch(call.call_id)
            payload: dict[str, Any] | None
            if receipt.name != call.name:
                payload = {"error": "invalid_arguments"}
            else:
                payload = (
                    receipt.output
                    if receipt.status == "ok"
                    else {"error": receipt.status}
                )
            outputs.append(
                {
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": json.dumps(payload),
                }
            )
        return outputs

    def dispatch(self, call_id: str) -> ToolReceipt:
        entry_id, receipt = self.calls[call_id]
        if receipt.status != "pending":
            return receipt

        started = perf_counter()
        try:
            arguments, result_model, _ = TOOL_CONTRACTS[receipt.name]
            args: Contract | None
            result: Contract | None
            mode = None
            if receipt.name == "parse_resume_profile":
                result = parse_resume(
                    ParseResumeProfile(
                        resume_text=self.request.resume_text or self.request.message,
                    )
                )
                args = None
            else:
                args = arguments.model_validate_json(json.dumps(receipt.arguments))
                result = None
                if isinstance(args, SearchInternships):
                    result, mode = retrieve_with_mode(self.conn, self.user_id, args)

            with self.conn.begin():
                if isinstance(args, (SaveUserPreference, RecordFeedback)):
                    result = self.write(receipt, args)
                output = result_model.model_validate(result).model_dump(mode="json")
                resolved = receipt.model_copy(
                    update={
                        "status": "ok",
                        "output": output,
                        "retrieval_mode": mode,
                        "elapsed_ms": round((perf_counter() - started) * 1000),
                    }
                )
                store.finish_receipt(self.conn, entry_id, resolved)
        except ToolForbidden:
            resolved = self.fail(entry_id, receipt, "forbidden")
        except APITimeoutError:
            resolved = self.fail(entry_id, receipt, "timeout")
        except sa.exc.OperationalError as exc:
            if exc.connection_invalidated:
                raise
            status: FailureCode = (
                "timeout"
                if getattr(exc.orig, "sqlstate", None) == "57014"
                else "unavailable"
            )
            resolved = self.fail(entry_id, receipt, status)
        except (OpenAIError, DraftUnavailable, ValidationError):
            resolved = self.fail(entry_id, receipt, "unavailable")

        self.calls[call_id] = (entry_id, resolved)
        return resolved

    def fail(
        self, entry_id: UUID, receipt: ToolReceipt, status: FailureCode
    ) -> ToolReceipt:
        logger.info(
            "Tool %s ended with %s for turn %s",
            receipt.name,
            status,
            self.request.turn_id,
        )
        resolved = receipt.model_copy(update={"status": status})
        with self.conn.begin():
            store.finish_receipt(self.conn, entry_id, resolved)
        return resolved

    def write(
        self, receipt: ToolReceipt, args: SaveUserPreference | RecordFeedback
    ) -> WriteAck:
        # An interrupted turn can get a new model call ID for the same authorized action.
        if any(
            previous.status == "ok"
            and previous.name == receipt.name
            and previous.arguments == receipt.arguments
            for previous in self.receipts()
        ):
            return WriteAck(applied=True)
        if isinstance(args, SaveUserPreference):
            if (
                args.user_id != self.user_id
                or normal_patch(args.preference_patch) != self.authorized_patch()
            ):
                raise ToolForbidden
            store.save_preferences(
                self.conn, self.user_id, normal_patch(args.preference_patch)
            )
        else:
            action = self.request.feedback
            if (
                args.user_id != self.user_id
                or action is None
                or args.internship_id != action.internship_id
                or args.event_type != action.event_type
                or not store.was_exposed(self.conn, self.user_id, args.internship_id)
            ):
                raise ToolForbidden
            store.add_interaction(
                self.conn, self.user_id, args.internship_id, args.event_type
            )
        return WriteAck(applied=True)


class ToolForbidden(Exception):
    pass
