"""M4.0 可观测性：Trace 协议、单写入者记录器、审计与 EDA 调用证据。"""
from __future__ import annotations

from .audit import AUDIT_SCHEMA, audit_events, audit_trace, read_trace
from .eda import EdaCallEvidence, EdaEvidenceError, from_cli_record, make_eda_call, new_call_id
from .events import (
    ALLOWED_STATUS_BY_EVENT,
    EVENT_TYPES,
    SCHEMA_VERSION,
    STATUSES,
    TERMINAL_REASON_BY_STATUS,
    TERMINAL_STATUSES,
    TraceValidationError,
    TraceWriteError,
    event_errors,
    terminal_reason_for,
    validate_event,
)
from .orchestration import StageResult, TracedOrchestrator, record_stage_outcome
from .paths import (
    PATH_BASIS,
    PathPrivacyError,
    file_ref,
    normalize_run_relative,
    sha256_file,
)
from .trace_recorder import (
    DEFAULT_TRACE_FILENAME,
    StageScope,
    StepScope,
    TraceRecorder,
    stage_instance_id,
)

__all__ = [
    "ALLOWED_STATUS_BY_EVENT",
    "AUDIT_SCHEMA",
    "DEFAULT_TRACE_FILENAME",
    "EVENT_TYPES",
    "EdaCallEvidence",
    "EdaEvidenceError",
    "PATH_BASIS",
    "PathPrivacyError",
    "SCHEMA_VERSION",
    "STATUSES",
    "StageResult",
    "StageScope",
    "StepScope",
    "TERMINAL_REASON_BY_STATUS",
    "TERMINAL_STATUSES",
    "TraceRecorder",
    "TraceValidationError",
    "TraceWriteError",
    "TracedOrchestrator",
    "audit_events",
    "audit_trace",
    "event_errors",
    "file_ref",
    "from_cli_record",
    "make_eda_call",
    "new_call_id",
    "normalize_run_relative",
    "read_trace",
    "record_stage_outcome",
    "sha256_file",
    "stage_instance_id",
    "terminal_reason_for",
    "validate_event",
]
