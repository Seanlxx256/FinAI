"""Typed tool registry for the LLM-first CA research runtime.

Tools are capabilities, not a pre-computed research menu.  The model may call
any registered tool with its own arguments; the registry only validates the
tool's input schema and executes it.  It never chooses the next tool.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .state import DocumentRecord, ResearchState


class ToolArgumentError(ValueError):
    """The model's tool arguments do not satisfy the tool's input schema."""


@dataclass
class ToolResult:
    ok: bool
    summary: str
    data: dict = field(default_factory=dict)
    error: str = ""
    documents: list[DocumentRecord] = field(default_factory=list)

    def to_observation(self) -> dict:
        return {
            "ok": self.ok,
            "summary": self.summary,
            "error": self.error,
            "data": self.data,
        }


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict
    handler: Callable[[dict, ResearchState], ToolResult]
    version: str = "1"
    read_only: bool = True
    requires_network: bool = False

    def public_spec(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def validate_arguments(schema: dict, arguments: Any) -> None:
    if not isinstance(arguments, dict):
        raise ToolArgumentError("arguments must be a JSON object")
    required = schema.get("required") or []
    for name in required:
        if name not in arguments or arguments[name] is None:
            raise ToolArgumentError(f"missing required argument {name!r}")
    properties = schema.get("properties") or {}
    for name, value in arguments.items():
        spec = properties.get(name)
        if spec is None:
            if schema.get("additionalProperties") is False:
                raise ToolArgumentError(f"unknown argument {name!r}")
            continue
        expected = spec.get("type")
        if isinstance(expected, list):
            if not any(_matches_type(value, item) for item in expected):
                raise ToolArgumentError(f"argument {name!r} has the wrong type")
        elif isinstance(expected, str) and not _matches_type(value, expected):
            raise ToolArgumentError(f"argument {name!r} must be {expected}")
        if "enum" in spec and value not in spec["enum"]:
            raise ToolArgumentError(f"argument {name!r} is not an allowed value")
        if isinstance(value, int) and not isinstance(value, bool):
            if "minimum" in spec and value < spec["minimum"]:
                raise ToolArgumentError(f"argument {name!r} is below its minimum")
            if "maximum" in spec and value > spec["maximum"]:
                raise ToolArgumentError(f"argument {name!r} is above its maximum")
        if isinstance(value, str):
            if "minLength" in spec and len(value) < spec["minLength"]:
                raise ToolArgumentError(f"argument {name!r} is too short")
            if "maxLength" in spec and len(value) > spec["maxLength"]:
                raise ToolArgumentError(f"argument {name!r} is too long")


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"duplicate tool {spec.name!r}")
        self._tools[spec.name] = spec

    def names(self) -> list[str]:
        return list(self._tools)

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def catalog(self) -> list[dict]:
        return [spec.public_spec() for spec in self._tools.values()]

    def versions(self) -> dict[str, str]:
        return {name: spec.version for name, spec in self._tools.items()}

    def execute(self, name: str, arguments: Any, state: ResearchState) -> ToolResult:
        spec = self._tools.get(name)
        if spec is None:
            return ToolResult(False, f"unknown tool {name!r}", error=f"unknown tool {name!r}")
        try:
            validate_arguments(spec.input_schema, arguments)
        except ToolArgumentError as exc:
            return ToolResult(False, f"invalid arguments for {name}: {exc}", error=str(exc))
        try:
            result = spec.handler(arguments, state)
            if not isinstance(result, ToolResult):
                raise TypeError("tool handler did not return ToolResult")
            return result
        except Exception as exc:  # tool failure is an observation, never a crash of the agent
            return ToolResult(False, f"{name} failed: {type(exc).__name__}: {exc}",
                              error=f"{type(exc).__name__}: {exc}")


# ---------------------------------------------------------------------------
# Schema reference tools (domain contract, not a research menu)
# ---------------------------------------------------------------------------

def register_contract_tools(registry: ToolRegistry) -> None:
    from ..ca_field_registry import ACTIONS

    status_options = ["PRESENT", "DERIVED", "NOT_DISCLOSED_AT_ANNOUNCEMENT",
                      "NOT_APPLICABLE", "UNRESOLVED"]

    def list_action_types(arguments: dict, state: ResearchState) -> ToolResult:
        actions = [
            {
                "action_type": action,
                "label": schema.label,
                "required_fields": list(schema.required_fields),
            }
            for action, schema in sorted(ACTIONS.items())
        ]
        return ToolResult(True, f"{len(actions)} action types available", {"actions": actions})

    def get_action_contract(arguments: dict, state: ResearchState) -> ToolResult:
        from ..ca_field_registry import required_fields_for_region

        action = str(arguments["action_type"]).strip().upper()
        schema = ACTIONS.get(action)
        if schema is None:
            return ToolResult(False, f"unknown action type {action!r}",
                              error=f"unknown action type {action!r}")
        required = list(required_fields_for_region(action, state.region))
        data = {
            "action_type": action,
            "label": schema.label,
            "required_fields": required,
            "field_kinds": dict(schema.field_kinds),
            "field_aliases": {k: list(v) for k, v in schema.aliases.items()},
            "status_options": status_options,
            "region": state.region,
            "identity_format_notes": [
                "For issuer_identity, include the ticker and, when shown in the task or documents, the legal issuer name and CIK; a structured value such as {\"ticker\": \"...\", \"name\": \"...\", \"cik\": \"...\"} is preferred.",
                "For target_identity, acquirer_identity, parent_identity, receiving_security and similar party fields, use the legal entity name as stated in the document; do not append affiliates or subsidiaries that are not part of the named party.",
            ],
        }
        if action == "MERGER_AND_ACQUISITION":
            data["conditional_notes"] = [
                "target_identity is the company being acquired/merged away; acquirer_identity is the acquiring or surviving entity. The task ticker/filing issuer can be either side, so determine roles from the document's own definitions (Target, Acquirer, Parent, Company, 'will merge with and into'). Do not swap them.",
                "Cash-only consideration may make stock_term, receiving_security and receiving_currency not applicable; stock-only consideration may make cash_term and cash_ccy not applicable.",
                "stock_term, receiving_security and receiving_currency describe consideration received by target holders. In an all-cash merger, do not mark them PRESENT based on the conversion of Merger Sub shares or on surviving-company equity held by the acquirer; mark them NOT_APPLICABLE with a note. cash_term/cash_ccy carry the target holders' consideration.",
                "option_election is required only when holders have an election; if there is no election, record NOT_APPLICABLE with a note.",
                "event_dates should include announcement_date: the date the agreement was executed or the press release was issued, which may differ from the task anchor or the 8-K filing date. Include only event_dates keys that the cited contiguous quote supports.",
            ]
        if action == "REGULAR_CASH_DIVIDEND":
            data["conditional_notes"] = [
                "US T+1 settlement (effective 2024-05-28): when the ex-date is not separately disclosed, the ex-date equals the record date. Record it as DERIVED with the record-date quote and a basis stating the T+1 rule; do not apply the old T+2 convention.",
                "When ex_date is DERIVED, also include a grounded record_date claim so the T+1 relation can be verified.",
                "For a US issuer, currency USD may be DERIVED from a bare '$' amount: use a verbatim quote containing the amount and a basis explaining the symbol; never put an explanation in the quote field.",
            ]
        if action == "STOCK_SPLIT_REVERSE":
            data["conditional_notes"] = [
                "ex_date is the first trading date on which the shares trade on a split-adjusted basis; a legal effective date disclosed in the filing may be earlier. Prefer the split-adjusted trading date when disclosed.",
                "split_ratio may be expressed as '2-for-1'; split_direction must be forward or reverse.",
            ]
        if action == "STOCK_OR_BONUS_DIVIDEND":
            data["conditional_notes"] = [
                "split_ratio should be expressed in the form stated by the issuer (for example '50%' or '2-for-1'), not only as a bare decimal; split_direction is 'bonus' for a stock/bonus dividend.",
                "If the document distinguishes a distribution/payment date from an ex-dividend date, record the actual ex-dividend/trading date as ex_date and note the distinction.",
                "Do not add a separate distribution_date key to the event: distribution_date is an alias of ex_date and providing both triggers duplicate_field_alias. Use ex_date and mention the distinction in its note or basis.",
            ]
        if action == "RETURN_OF_CAPITAL":
            data["conditional_notes"] = [
                "If the issuer describes the distribution as a return of capital (or a return-of-capital component), classify it as RETURN_OF_CAPITAL rather than REGULAR_CASH_DIVIDEND and include the official capital-return classification required by the contract.",
            ]
        if action == "DEMERGER_OR_SPIN_OFF":
            data["conditional_notes"] = [
                "parent_identity is the parent/issuer whose shares are distributed; child_ticker, child_ccy and child_issuance describe the spun-off entity and the shares issued to parent holders.",
                "stock_rate is the distribution ratio (child shares per parent share, e.g. '1-for-1'); child_ticker must be the actual listed ticker of the spun-off entity, not a placeholder such as 'SpinCo'; child_issuance is the number/ratio of child shares issued, not a description of the transaction.",
                "ex_date is the distribution/ex-dividend trading date for the spin-off; do not use the announcement date or the expected closing quarter as ex_date.",
                "A spin-off announcement may only describe the plan and may not yet disclose the distribution ratio, child ticker/currency, share issuance or ex-date. Mark only what the document actually states as PRESENT and use NOT_DISCLOSED_AT_ANNOUNCEMENT (value=null + basis/note) for the rest; do not assume a one-for-one distribution.",
            ]
        if action == "TRADING_SUSPENSION":
            data["conditional_notes"] = [
                "halt_start_at is the ISO calendar date (YYYY-MM-DD) on which the suspension begins; it can differ from the task announcement date, so read the order's effective date (for example '8:00 PM ET on December 14, 2026' means 2026-12-14). Do not return a timezone timestamp; put the source time/zone in basis or note if useful.",
                "trading_resumption_at is only a date the document explicitly states as when trading resumes. A scheduled suspension end date (for example 'through 7:59 PM ET on December 28, 2026') is not a resumption date; if resumption is not announced, use NOT_DISCLOSED_AT_ANNOUNCEMENT with value=null and a basis/note.",
                "affected_market is the scope of the regulatory suspension (for example 'US securities markets'), not just the issuer's listing venue; do not narrow it to a venue such as 'Nasdaq Capital Market' — record the listing venue in basis/note if relevant. issuer_identity uses the issuer's legal name and CIK as shown in the order.",
            ]
        if action == "DELISTING":
            data["conditional_notes"] = [
                "delisting_effective_date is the effective date of the delisting/removal from trading. It is often stated as 'expected to become effective on or about <date>' or derived from a Form 25 filing date plus the applicable effective period; quote the exact contiguous sentence from the source that states the date or the underlying facts, and put any calculation in basis. Do not combine separate sentences with brackets or an ellipsis inside the quote.",
                "If the disclosure does not establish the effective date, use NOT_DISCLOSED_AT_ANNOUNCEMENT (value=null + basis/note) rather than leaving a required field UNRESOLVED.",
            ]
        return ToolResult(True, f"contract for {action}", data)

    registry.register(ToolSpec(
        name="list_action_types",
        description=("List the canonical corporate-action types and their contract field names. "
                     "Use get_action_contract for role/format details."),
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        handler=list_action_types,
        version="8",
    ))
    registry.register(ToolSpec(
        name="get_action_contract",
        description=("Get the required fields, field kinds, aliases and status vocabulary "
                     "for one canonical action type. This is reference data, not an instruction on how to research."),
        input_schema={
            "type": "object",
            "properties": {
                "action_type": {"type": "string", "minLength": 2, "maxLength": 64},
            },
            "required": ["action_type"],
            "additionalProperties": False,
        },
        handler=get_action_contract,
        version="8",
    ))
