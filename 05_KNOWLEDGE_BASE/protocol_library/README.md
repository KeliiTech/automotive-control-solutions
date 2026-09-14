# Protocol Library

Phase 6 status: populated standards-backed seed index.

Primary artifact:
- `protocol_index.csv`

Rules:
- Protocol facts should cite SAE, ISO, IEEE, standards organizations, or official vendor protocol documentation first.
- Standards abstracts are acceptable for index-level references, but normative decoding tables require licensed standards text.
- ACS may document message structure, transport layers, service categories, and safe decoding workflow.
- ACS must not implement or document seed/key bypass, security defeat, emissions defeat, or unauthorized reprogramming procedures.

Important additions:
- `proto:isotp` is included because UDS/OBD messages over CAN often depend on ISO 15765-2 segmentation.
- `proto:doip` is included because modern Automotive Ethernet diagnostics often depend on ISO 13400.
