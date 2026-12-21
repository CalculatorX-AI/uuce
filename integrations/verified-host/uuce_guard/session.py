"""One bounded in-memory conversion context, owned by the trusted application."""
from dataclasses import dataclass, replace
import re
from threading import Lock
from time import monotonic
from typing import Optional

from . import _authorization, _bind, _run_bound, _stop, client_version
from .candidate import OMITTED, aligned_candidate
from .intent import bind_fields, withheld, MISSING_TEMPERATURE_ROLE
from .feedback import language
from .clarification import answer
from .continuation import revise, unclear_unit, resolve_unit
from .fields import Fields, TracedFields, NAMES
from .scenario import is_scenario, restated, retains_subject, scenario
from .observed import embedded_trial, observed_edit
from .reference import continuation, embedded_condition


@dataclass(frozen=True)
class _Context:
    original_request: str
    binding: TracedFields
    turn: int
    expires_at: float
    baseline: Optional[TracedFields] = None
    unit_choice: Optional[str] = None
    subject: Optional[str] = None
    initial: Optional[TracedFields] = None
    value_options: tuple = ()

    def options_for_target(self, text):
        """Only a literal target edit may be held while the user chooses a reading."""
        first, last = self.initial, self.binding
        if (not first or self.baseline or last.fields.question or last.fields.work_expression
                or last.fields.role != "scalar" or first.fields.value == last.fields.value
                or (first.fields.source, first.fields.kind, first.fields.role) !=
                   (last.fields.source, last.fields.kind, last.fields.role)):
            return ()
        edit = self.edit(text, paired=False)
        if not edit or edit[1] != "target" or edit[0].status != "READY":
            return ()
        target = edit[0].quantity[2]
        try:
            return tuple(b.advance(replace(b.fields, target=target), self.turn+1, text, "target")
                         for b in (first, last))
        except ValueError:
            return ()

    def select_value(self, text):
        first, last = self.value_options
        answer = text.strip().removesuffix("。").removesuffix(".").strip().lower()
        if answer == first.fields.value or re.fullmatch(
                r"(?:please )?(?:use )?(?:the )?(?:original|first)(?: input| value| amount)?|"
                r"(?:请)?(?:选|用|选用)?(?:最初|一开始|第一次)的?(?:数值|输入值|数字)?", answer):
            return first
        if answer == last.fields.value or re.fullmatch(
                r"(?:please )?(?:use )?(?:the )?(?:corrected|latest|updated)(?: input| value| amount)?|"
                r"(?:请)?(?:选|用|选用)?(?:更正后|修正后|修改后|最新)的?(?:数值|输入值|数字)?", answer):
            return last
        return None

    def edit(self, text, *, paired):
        fields = self.binding.fields
        if self.unit_choice:
            return resolve_unit(fields,text,self.unit_choice)
        if not fields.question:
            last = self.binding.evidence[NAMES.index("value")]
            change = revise(fields, text, origin=self.original_request, paired=paired,
                            last_value=last.text if last else "", value_edited=bool(last and last.method == "value"))
            if not change and paired:
                prior = last.text if last else ""
                return (restated(fields, text, self.original_request, prior)
                        or observed_edit(fields, text, self.original_request, prior)
                        or continuation(fields, text, prior))
            return change
        intent = answer(fields, text)
        if intent is not None:
            return intent, "clarification"
        return None


class ConversionSession:
    """Scope to one authenticated user and conversation. Do not register this as a model tool."""

    def __init__(self, *, user_id, session_id, ttl_seconds=300, require_grounding=False):
        if (not all(isinstance(k, str) and k.strip() for k in (user_id, session_id))
                or type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 3600):
            raise ValueError("Provide user and session IDs and a lifetime of 1 to 3600 seconds")
        self._owner = (user_id, session_id)
        self._require_grounding = require_grounding
        self._ttl = ttl_seconds
        self._state = None
        self._lock = Lock()

    def reset(self):
        """Call on logout or when the application switches tasks."""
        with self._lock:
            self._state = None

    def discard_scenario(self, *, user_id, session_id):
        """Restore the original verified fields only. Never executes or extends expiry."""
        if (user_id, session_id) != self._owner:
            raise ValueError("Wrong user or session")
        with self._lock:
            active = self._state
            if active and monotonic() >= active.expires_at:
                self._state = None
                return False
            if not active or not active.baseline:
                return False
            self._state = replace(active, binding=active.baseline, baseline=None, unit_choice=None, subject=None, value_options=())
            return True

    def turn(self, message, *, user_id, session_id, chat, use_case, propose=None, candidate=OMITTED):
        """Pass a trusted user-channel message. Never accept assistant text as confirmation."""
        if (user_id, session_id) != self._owner:
            raise ValueError("Wrong user or session")
        if (not isinstance(message, dict) or set(message) != {"role", "content"}
                or message["role"] != "user" or not isinstance(message["content"], str)):
            raise ValueError("Expected a trusted user message")
        with self._lock:
            return self._turn(message["content"], chat, use_case, propose, candidate)

    def _turn(self, text, chat, use_case, propose, candidate):
        previous, self._state = self._state, None
        lang = language(text)
        if use_case != "standalone_low_risk" or client_version != "0.18.5" or not callable(chat):
            return _stop("UNVERIFIED", lang)
        if not text.strip() or len(text) > 512:
            return _stop("INVALID_REQUEST", lang)
        # Cancellation consumes the pending edit too. Restoring a hypothetical
        # baseline remains a distinct, authenticated discard_scenario action.
        if stopped := withheld(text):
            return _stop(stopped.reason, lang)
        now = monotonic()
        # An explicitly unknown role cannot inherit a prior point or interval.
        if previous and (previous.expires_at <= now or MISSING_TEMPERATURE_ROLE.search(text)):
            previous = None
        selected = None
        if previous and previous.value_options:
            selected = previous.select_value(text)
            if selected is None:
                return _stop("RESTATE", lang)
        elif previous and not previous.unit_choice:
            # After a correction, "original" can refer to two different
            # readings. A proposed tool call cannot choose between them.
            latest = previous.binding.evidence[NAMES.index("value")]
            if (latest and latest.method == "value" and
                    re.search(r"\boriginal (?:input(?! unit\b)|amount|value|number|measurement)\b|"
                              r"(?:最初|一开始|第一次)的?(?:输入值|数值|数字)|"
                              r"(?:保持|保留|沿用)原(?:来的?)?(?:长度|重量|时长|数值|数字)", text, re.I)
                    and not re.search(r"[0-9０-９]", text)):
                options = previous.options_for_target(text)
                if not options:
                    return _stop("RESTATE", lang)
                first, last = (b.fields.value for b in options)
                question = (f"请确认要用最初的 {first}，还是更正后的 {last}？" if lang == "zh" else
                            f"Use the original value {first} or the corrected value {last}?")
                self._state = replace(previous, value_options=options, turn=previous.turn+1)
                stop = _stop("RESTATE", lang, missing_fields=("value",))
                return replace(stop, final=dict(stop.final, question=question))
            choice = unclear_unit(previous.binding.fields,text)
            if choice:
                self._state = replace(previous,unit_choice=choice,turn=previous.turn+1)
                return _stop("UNIT_PAIR",lang,detail="UNIT_PURPOSE")
        # A continuation is parsed against the permitted field changes only.
        # Only a subject reference may consult the original wording. Amounts
        # and units are inherited exclusively from the verified binding.
        if selected:
            change = bind_fields(selected.fields, validate=True), "clarification"
        else:
            change = previous.edit(text, paired=candidate is not OMITTED) if previous else None
        hypothetical = previous is not None and not previous.unit_choice and (
            is_scenario(text) or embedded_trial(text) or (change is not None and embedded_condition(text)))
        if hypothetical and change is None:
            last = previous.binding.evidence[NAMES.index("value")]
            change = scenario(previous.binding.fields,text,previous.original_request,last.text if last else "")
            if candidate is OMITTED:
                return _stop("RESTATE", lang)
        if (not change and previous and not previous.unit_choice and not previous.binding.fields.question
                and candidate is not OMITTED and propose is None):
            last = previous.binding.evidence[NAMES.index("value")]
            change = aligned_candidate(text,candidate,previous.binding.fields,
                                       previous.subject or (last.text if last else ""),
                                       origin=previous.original_request)
            if change and embedded_condition(text):
                hypothetical = True
        if hypothetical and change is None:
            return _stop("RESTATE", lang)
        quote = None
        if change is None:
            follow = re.match(r"(?i)^(?:(?:what|how) about |(?:那么|那)\s*)[0-9]", text.strip())
            if follow and (previous or candidate is OMITTED or propose is not None):
                return _stop("RESTATE", lang)
            original, turn, until = text, 1, now + self._ttl
            method = "request"
            intent, quote = _bind(text, propose, candidate)
            # In a fresh session a discourse marker cannot supply missing
            # fields. Only a completely self-contained, literal pair survives.
            if follow and (intent.status != "READY" or
                           not {"value","source","target"} <= {m.field for m in intent.literals}):
                return _stop("RESTATE", lang)
        else:
            intent, method = change
            original, turn, until = previous.original_request, previous.turn+1, previous.expires_at

        if intent.status != "READY" and not intent.pending:
            return _stop(intent.reason, lang, choices=intent.choices, detail=intent.detail)
        fields = intent.pending or Fields(*intent.quantity, work_expression=intent.work_expression)
        if selected:
            binding = selected
        elif change is None or method=="request":
            binding = TracedFields.start(fields, turn, text, intent.literals)
        else:
            try:
                binding = previous.binding.advance(fields, turn, text, method)
            except ValueError:
                return _stop("RESTATE", lang)
        baseline = previous.baseline if change else None
        if hypothetical and baseline is None:
            baseline = previous.binding
        subject = None
        if change and not previous.binding.fields.question:
            if method=="target":
                subject = previous.subject
            elif method=="value" and hypothetical:
                last = previous.binding.evidence[NAMES.index("value")]
                anchor = previous.subject or (last.text if last else "")
                if anchor and retains_subject(text,fields,anchor):
                    subject = anchor
        initial = previous.initial if change and method != "request" else None
        state = _Context(original, binding, turn, until, baseline, subject=subject, initial=initial)
        if fields.question:
            # Only facts derived from user messages can survive a clarification.
            self._state = state
            return _stop(intent.reason, lang, choices=intent.choices, missing_fields=fields.unresolved)

        def authorize():
            return monotonic() < until and _authorization(text, chat)() and monotonic() < until

        outcome = _run_bound(intent, use_case, authorize, lang, quote=quote, candidate=candidate,
                             text=text, method=method, require_grounding=self._require_grounding)
        if outcome.execution is not None:
            evidence = binding.audit()
            choices = {slot["turn"]:slot["user_text"] for slot in evidence.values()
                       if slot["method"]=="clarification"}
            if selected:
                choices[turn] = text
            outcome.execution["context"] = dict(original_request=original, current_request=text,
                                                user_choices=[choices[k] for k in sorted(choices)])
            outcome.execution["field_evidence"] = evidence
            if baseline is not None:
                outcome.execution["context"]["hypothetical"] = True
        if outcome.code == "VERIFIED":
            if monotonic() >= until:
                return _stop("RESTATE", lang)
            # Only a verified binding survives. Neither an answer nor a model
            # proposal is stored. Edits keep the original absolute expiry.
            self._state = replace(state, initial=state.initial or binding)
        return outcome
