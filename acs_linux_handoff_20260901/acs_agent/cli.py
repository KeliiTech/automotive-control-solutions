import json, sys
from pathlib import Path
from .j1939 import DiagnosticEvidenceLedger, parse_payload
from .report import render_evidence_html

def main() -> int:
    if len(sys.argv) not in {2, 4} or (len(sys.argv) == 4 and sys.argv[2] != "--html"):
        print("usage: python -m acs_agent.cli <fixture.json> [--html report.html]", file=sys.stderr); return 2
    data = json.loads(Path(sys.argv[1]).read_text())
    record = parse_payload(data["payload"], message_type=data["message_type"], source=data["source"], captured_at=data["captured_at"], pgn=data.get("pgn"), source_address=data.get("source_address"))
    ledger = DiagnosticEvidenceLedger(); ledger.append(record)
    if len(sys.argv) == 4:
        Path(sys.argv[3]).write_text(render_evidence_html(record), encoding="utf-8")
        print(f"wrote {sys.argv[3]}")
    else:
        print(json.dumps({"case_state": "evidence_collection", "confirmed_facts": [f"{record['message_type']} payload decoded", f"{record['dtc_count']} DTC record(s) present"], "dtcs": record["dtcs"], "safety": "not_assessed", "clear_capability": False, "limitations": [record["transport"]]}, indent=2))
    return 0

if __name__ == "__main__": raise SystemExit(main())
