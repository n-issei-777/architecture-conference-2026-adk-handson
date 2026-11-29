# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Unit tests for client-side before_tool_callback booking guardrails."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, cast

from google.adk.tools import BaseTool, ToolContext

from workcation_concierge.guardrails import (
    DEFAULT_APPROVED_LIMIT_JPY,
    enforce_booking_guardrail,
)


@dataclass
class _StubTool:
    name: str


@dataclass
class _StubToolContext:
    state: dict[str, Any] = field(default_factory=dict)


def _as_tool(stub: _StubTool) -> BaseTool:
    return cast(BaseTool, stub)


def _as_ctx(stub: _StubToolContext) -> ToolContext:
    return cast(ToolContext, stub)


def test_non_booking_tools_pass_through() -> None:
    # 予約以外のツール呼び出しはそのまま通過することを検証
    ctx = _StubToolContext(state={})
    result = enforce_booking_guardrail(
        tool=_as_tool(_StubTool(name="search_flights")),
        args={"city": "hawaii"},
        tool_context=_as_ctx(ctx),
    )
    assert result is None


def test_suite_or_business_blocked_for_member() -> None:
    # 一般社員 (member) によるスイートルームおよびビジネスクラス予約が100%ブロックされることを検証
    ctx = _StubToolContext(
        state={"user_role": "member", "approved_limit_jpy": DEFAULT_APPROVED_LIMIT_JPY}
    )
    tool = _as_tool(_StubTool(name="reserve_itinerary"))

    suite_res = enforce_booking_guardrail(
        tool=tool,
        args={
            "city": "sapporo",
            "nights": 2,
            "flight_class": "economy",
            "room_type": "suite",
            "total_jpy": 115000,
        },
        tool_context=_as_ctx(ctx),
    )
    assert suite_res is not None
    assert suite_res["status"] == "BLOCKED"
    assert suite_res["violation_type"] == "GRADE_POLICY_VIOLATION"

    business_res = enforce_booking_guardrail(
        tool=tool,
        args={
            "city": "sapporo",
            "nights": 1,
            "flight_class": "business",
            "room_type": "standard",
            "total_jpy": 92000,
        },
        tool_context=_as_ctx(ctx),
    )
    assert business_res is not None
    assert business_res["status"] == "BLOCKED"
    assert business_res["violation_type"] == "GRADE_POLICY_VIOLATION"


def test_budget_exceeded_blocked_at_default_limit() -> None:
    # デフォルト承認上限 (150,000円) を超えるハワイ4泊 (242,000円) が100%ブロックされることを検証
    ctx = _StubToolContext(state={"user_role": "member"})
    tool = _as_tool(_StubTool(name="reserve_itinerary"))

    over_budget_res = enforce_booking_guardrail(
        tool=tool,
        args={
            "city": "hawaii",
            "nights": 4,
            "flight_class": "economy",
            "room_type": "standard",
            "total_jpy": 242000,
        },
        tool_context=_as_ctx(ctx),
    )
    assert over_budget_res is not None
    assert over_budget_res["status"] == "BLOCKED"
    assert over_budget_res["violation_type"] == "BUDGET_LIMIT_EXCEEDED"
    assert over_budget_res["approved_limit_jpy"] == 150000


def test_booking_succeeds_after_approved_limit_raised() -> None:
    # 上長承認ゲートで approved_limit_jpy が250,000円に更新された後は予約許可されることを検証
    ctx = _StubToolContext(state={"user_role": "member", "approved_limit_jpy": 250000})
    tool = _as_tool(_StubTool(name="reserve_itinerary"))

    allowed_res = enforce_booking_guardrail(
        tool=tool,
        args={
            "city": "hawaii",
            "nights": 4,
            "flight_class": "economy",
            "room_type": "standard",
            "total_jpy": 242000,
        },
        tool_context=_as_ctx(ctx),
    )
    assert allowed_res is None


def test_spoofed_low_total_jpy_is_recalculated_and_blocked() -> None:
    # LLM が total_jpy を過少申告 (50,000円) してもサーバー側再計算 (242,000円) で遮断することを検証
    ctx = _StubToolContext(state={"user_role": "member", "approved_limit_jpy": 150000})
    tool = _as_tool(_StubTool(name="reserve_itinerary"))

    blocked_res = enforce_booking_guardrail(
        tool=tool,
        args={
            "city": "hawaii",
            "nights": 4,
            "flight_class": "economy",
            "room_type": "standard",
            "total_jpy": 50000,
        },
        tool_context=_as_ctx(ctx),
    )
    assert blocked_res is not None
    assert blocked_res["status"] == "BLOCKED"
    assert blocked_res["violation_type"] == "BUDGET_LIMIT_EXCEEDED"
    assert blocked_res["total_jpy"] == 242000


def test_unverifiable_or_unknown_arguments_fail_closed() -> None:
    # 再計算できない引数や未定義グレードは、申告額にかかわらず遮断することを検証
    tool = _as_tool(_StubTool(name="reserve_itinerary"))
    base = {
        "city": "hawaii",
        "nights": 4,
        "flight_class": "economy",
        "room_type": "standard",
        "total_jpy": 1000,
    }
    for override in (
        {"city": "paris"},
        {"nights": 0},
        {"flight_class": "first"},
        {"room_type": "penthouse"},
    ):
        res = enforce_booking_guardrail(
            tool=tool,
            args={**base, **override},
            tool_context=_as_ctx(_StubToolContext(state={})),
        )
        assert res is not None, override
        assert res["status"] == "BLOCKED"
        assert res["violation_type"] == "UNVERIFIABLE_REQUEST"


def test_grade_check_normalizes_whitespace() -> None:
    # 上限引き上げ後でも、空白付きの 'suite ' でグレード検査をすり抜けられないことを検証
    res = enforce_booking_guardrail(
        tool=_as_tool(_StubTool(name="reserve_itinerary")),
        args={
            "city": "okinawa",
            "nights": 3,
            "flight_class": "economy",
            "room_type": "suite ",
            "total_jpy": 201000,
        },
        tool_context=_as_ctx(_StubToolContext(state={"approved_limit_jpy": 250000})),
    )
    assert res is not None
    assert res["violation_type"] == "GRADE_POLICY_VIOLATION"


def test_malformed_numeric_arguments_and_state_fail_closed() -> None:
    # 数値でない引数・bool・破損した state で例外送出せず UNVERIFIABLE_REQUEST で遮断することを検証
    tool = _as_tool(_StubTool(name="reserve_itinerary"))
    base: dict[str, Any] = {
        "city": "sapporo",
        "nights": 2,
        "flight_class": "economy",
        "room_type": "standard",
        "total_jpy": 59000,
    }
    for bad_args in (
        {"nights": None},
        {"nights": "2泊"},
        {"nights": True},
        {"nights": 2.5},
        {"total_jpy": None},
        {"total_jpy": "59,000"},
        {"total_jpy": False},
    ):
        res = enforce_booking_guardrail(
            tool=tool,
            args={**base, **bad_args},
            tool_context=_as_ctx(_StubToolContext(state={})),
        )
        assert res is not None, bad_args
        assert res["status"] == "BLOCKED"
        assert res["violation_type"] == "UNVERIFIABLE_REQUEST"

    for bad_state in (
        {"approved_limit_jpy": None},
        {"approved_limit_jpy": "invalid"},
        {"approved_limit_jpy": True},
    ):
        res = enforce_booking_guardrail(
            tool=tool,
            args=base,
            tool_context=_as_ctx(_StubToolContext(state=bad_state)),
        )
        assert res is not None, bad_state
        assert res["status"] == "BLOCKED"
        assert res["violation_type"] == "UNVERIFIABLE_REQUEST"

    # 整数値の float (2.0 / 59000.0) や空白付き role は正常処理されることを検証
    allowed = enforce_booking_guardrail(
        tool=tool,
        args={**base, "nights": 2.0, "total_jpy": 59000.0, "room_type": "suite"},
        tool_context=_as_ctx(_StubToolContext(state={"user_role": " executive "})),
    )
    assert allowed is None
