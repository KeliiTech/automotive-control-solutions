"""ACS local diagnostic agent baseline."""

from .agent import ACSAgent, AgentProfile, ToolRegistry
from .j1939 import DiagnosticEvidenceLedger, J1939PayloadError, parse_payload
from .local_model import LocalModelError, complete, discover_model
from .report import render_evidence_html
from .profile_store import ProfileStore
from .adjustments import AdjustmentPlan
from .storage import ACSDataStore
from .importer import import_text_document
from .heartbeat_intake import HeartbeatIntakeError, intake_heartbeat_session
from .can_frame_evidence import (
    CANFrameEvidenceError,
    intake_can_frame_evidence,
    replay_can_frame_evidence,
)
from .interface_manifest import (
    InterfaceCapabilityManifest,
    InterfaceManifestError,
    normalize_interface_manifest,
)
from .file_access import AppWorkspace, ApprovedFileReader, FileAccessDenied
from .sandbox import AppSandbox, CapabilityDenied, SandboxPolicy
from .protocol_catalog import ProtocolCatalog, ProtocolCatalogEntry, ProtocolEvidence
from .workflow import DiagnosticFinding, DiagnosticWorkflow, StructuredDiagnosticResult, build_diagnostic_result
from .case_persistence import CASE_KIND, persist_diagnostic_case
from .case_review import DiagnosticCaseReview, list_diagnostic_cases
from .diagnostic_review_contract import (
    DIAGNOSTIC_CASE_REVIEW_V1,
    SCHEMA_VERSION,
    diagnostic_case_review_from_payload,
)
from .case_review_summary import DiagnosticCaseSummary, OFFLINE_NON_ACTIONABLE, summarize_diagnostic_cases
from .assistant_result import (
    AssistantResult,
    AssistantResultError,
    DiagnosticCaseContext,
    complete_diagnostic_case,
    context_from_case_review,
)

__all__ = [
    "ACSAgent", "AgentProfile", "ToolRegistry", "DiagnosticEvidenceLedger",
    "J1939PayloadError", "parse_payload",
    "HeartbeatIntakeError", "intake_heartbeat_session",
    "CANFrameEvidenceError", "intake_can_frame_evidence", "replay_can_frame_evidence",
    "InterfaceCapabilityManifest", "InterfaceManifestError", "normalize_interface_manifest",
    "ProtocolCatalog", "ProtocolCatalogEntry", "ProtocolEvidence",
    "DiagnosticFinding", "DiagnosticWorkflow", "StructuredDiagnosticResult", "build_diagnostic_result",
    "CASE_KIND", "persist_diagnostic_case",
    "DiagnosticCaseReview", "list_diagnostic_cases",
    "DIAGNOSTIC_CASE_REVIEW_V1", "SCHEMA_VERSION", "diagnostic_case_review_from_payload",
    "DiagnosticCaseSummary", "OFFLINE_NON_ACTIONABLE", "summarize_diagnostic_cases",
    "AssistantResult", "AssistantResultError", "DiagnosticCaseContext", "complete_diagnostic_case",
    "context_from_case_review",
]
