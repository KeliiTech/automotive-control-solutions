import pytest
from acs_agent import AppWorkspace, FileAccessDenied

def test_app_workspace_allows_acs_documents_but_blocks_escape(tmp_path):
    workspace = AppWorkspace(tmp_path / "acs-data")
    target = workspace.write_text("knowledge/notes.md", "approved note")
    assert target.read_text() == "approved note"
    assert workspace.read_text("knowledge/notes.md") == "approved note"
    with pytest.raises(FileAccessDenied):
        workspace.write_text("../outside.txt", "blocked")
