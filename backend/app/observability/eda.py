"""EDA 单次调用证据（M4.0-R2 第 3 节）。

- 一次 EDA 操作一个 ``call_id``；
- ``evidence_ref`` 是结构化定位信息，而不只是日志文件名；
- ``real_eda_api_called`` 与 ``eda_operation_verified`` 严格分离；
- 未真正调用的回放证据必须标记 ``simulated=true``，不得冒充真实调用。
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from .paths import sha256_bytes


class EdaEvidenceError(ValueError):
    """EDA 调用证据不满足协议。"""


def new_call_id() -> str:
    return f"call-{uuid.uuid4()}"


def _payload_hash(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return sha256_bytes(raw.encode("utf-8"))


@dataclass
class EdaCallEvidence:
    call_id: str
    operation: str
    request_sha256: str
    response_sha256: str | None
    result_status: str
    evidence_ref: dict[str, Any]
    cli_log_name: str
    exit_code: int | None
    session_id: str | None = None
    argv_hash: str | None = None
    real_eda_api_called: bool = True
    eda_operation_verified: bool = False
    verification_ref: dict[str, Any] | None = None
    simulated: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not self.call_id:
            raise EdaEvidenceError("call_id is required")
        if not self.operation:
            raise EdaEvidenceError("operation is required (the EDA API, not the CLI subcommand)")
        if not self.evidence_ref:
            raise EdaEvidenceError("structured evidence_ref is required")
        for key in ("cli_log_name", "record_index", "request_id"):
            if key not in self.evidence_ref:
                raise EdaEvidenceError(f"evidence_ref missing {key}")
        if self.evidence_ref["request_id"] != self.call_id:
            raise EdaEvidenceError("evidence_ref.request_id must equal call_id")
        if not isinstance(self.evidence_ref["record_index"], int):
            raise EdaEvidenceError("evidence_ref.record_index must be an int")
        if self.eda_operation_verified:
            if not self.real_eda_api_called:
                raise EdaEvidenceError(
                    "eda_operation_verified=true requires real_eda_api_called=true"
                )
            if not self.verification_ref:
                raise EdaEvidenceError(
                    "eda_operation_verified=true requires verification_ref"
                )
        if self.simulated and self.real_eda_api_called:
            raise EdaEvidenceError("simulated evidence must not claim real_eda_api_called")
        if not self.simulated and self.response_sha256 is None:
            raise EdaEvidenceError("real EDA evidence requires response_sha256")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        payload = {
            "call_id": self.call_id,
            "operation": self.operation,
            "request_sha256": self.request_sha256,
            "response_sha256": self.response_sha256,
            "result_status": self.result_status,
            "evidence_ref": dict(self.evidence_ref),
            "cli_log_name": self.cli_log_name,
            "exit_code": self.exit_code,
            "session_id": self.session_id,
            "argv_hash": self.argv_hash,
            "real_eda_api_called": self.real_eda_api_called,
            "eda_operation_verified": self.eda_operation_verified,
            "verification_ref": self.verification_ref,
            "simulated": self.simulated,
        }
        payload.update(self.extra)
        return payload

    def verify(self, verification_ref: dict[str, Any]) -> "EdaCallEvidence":
        """标记该次操作已被后续读取/持久化验证。"""
        if not self.real_eda_api_called:
            raise EdaEvidenceError("cannot verify a call that never happened")
        if not verification_ref:
            raise EdaEvidenceError("verification_ref must not be empty")
        return EdaCallEvidence(
            call_id=self.call_id,
            operation=self.operation,
            request_sha256=self.request_sha256,
            response_sha256=self.response_sha256,
            result_status=self.result_status,
            evidence_ref=dict(self.evidence_ref),
            cli_log_name=self.cli_log_name,
            exit_code=self.exit_code,
            session_id=self.session_id,
            argv_hash=self.argv_hash,
            real_eda_api_called=self.real_eda_api_called,
            eda_operation_verified=True,
            verification_ref=dict(verification_ref),
            simulated=self.simulated,
            extra=dict(self.extra),
        )


def make_eda_call(
    *,
    operation: str,
    request: Any,
    response: Any | None,
    cli_log_name: str,
    record_index: int,
    session_id: str | None = None,
    exit_code: int | None = 0,
    result_status: str = "SUCCESS",
    call_id: str | None = None,
    simulated: bool = False,
    real_eda_api_called: bool | None = None,
    argv_hash: str | None = None,
) -> EdaCallEvidence:
    call_id = call_id or new_call_id()
    evidence = EdaCallEvidence(
        call_id=call_id,
        operation=operation,
        request_sha256=_payload_hash(request),
        response_sha256=None if response is None else _payload_hash(response),
        result_status=result_status,
        evidence_ref={
            "cli_log_name": cli_log_name,
            "record_index": record_index,
            "request_id": call_id,
        },
        cli_log_name=cli_log_name,
        exit_code=exit_code,
        session_id=session_id,
        argv_hash=argv_hash if argv_hash is not None else _payload_hash(request),
        real_eda_api_called=(
            (not simulated) if real_eda_api_called is None else real_eda_api_called
        ),
        simulated=simulated,
    )
    evidence.validate()
    return evidence


def from_cli_record(
    record: Any,
    *,
    operation: str,
    record_index: int = 0,
    session_id: str | None = None,
    simulated: bool = False,
    result_status: str | None = None,
) -> EdaCallEvidence:
    """从 ``CliRecord``（或其 dict）构造单次 EDA 操作证据。"""
    if isinstance(record, dict):
        argv = record.get("argv") or []
        stdout = record.get("stdout")
        exit_code = record.get("exitCode", record.get("exit_code"))
        log_name = record.get("logName", record.get("log_name"))
    else:
        argv = list(getattr(record, "argv", []) or [])
        stdout = getattr(record, "stdout", None)
        exit_code = getattr(record, "exit_code", None)
        log_name = getattr(record, "log_name", None)
    if not log_name:
        raise EdaEvidenceError("CLI record has no log name; evidence_ref cannot be located")
    if simulated:
        status = result_status or "SIMULATED_NOT_EXECUTED"
        response = None
    else:
        status = result_status or ("SUCCESS" if exit_code == 0 else "FAILED")
        response = stdout
    return make_eda_call(
        operation=operation,
        request=argv,
        response=response,
        cli_log_name=log_name,
        record_index=record_index,
        session_id=session_id,
        exit_code=exit_code,
        result_status=status,
        simulated=simulated,
    )


__all__ = [
    "EdaCallEvidence",
    "EdaEvidenceError",
    "from_cli_record",
    "make_eda_call",
    "new_call_id",
]
