import json
import os
import subprocess
import sys
from pathlib import Path

from docx import Document


ROOT = Path(__file__).resolve().parents[1]


def test_different_json_input_generates_different_company_report(tmp_path):
    base = json.loads((ROOT / "data" / "clients" / "client_001" / "essentials.json").read_text(encoding="utf-8-sig"))
    client_a = tmp_path / "client_a" / "essentials.json"
    client_b = tmp_path / "client_b" / "essentials.json"
    client_a.parent.mkdir()
    client_b.parent.mkdir()
    a_payload = json.loads(json.dumps(base))
    b_payload = json.loads(json.dumps(base))
    a_payload["step1_company"]["company_name"] = "Client Alpha Manufacturing"
    b_payload["step1_company"]["company_name"] = "Client Beta Services"
    client_a.write_text(json.dumps(a_payload), encoding="utf-8")
    client_b.write_text(json.dumps(b_payload), encoding="utf-8")

    out_a = tmp_path / "output_a"
    out_b = tmp_path / "output_b"
    env = os.environ.copy()
    env["USE_MOCK_LLM"] = "true"

    for client_json, output_dir in [(client_a, out_a), (client_b, out_b)]:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "backend.run_generate_report",
                "--client-json",
                str(client_json),
                "--output-dir",
                str(output_dir),
            ],
            cwd=ROOT,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        assert (output_dir / "insuracast_evidence_package.docx").exists()
        assert (output_dir / "insuracast_evidence_package.html").exists()
        assert (output_dir / "scoring_dashboard.html").exists()
        assert (output_dir / "scoring_summary.json").exists()
        assert (output_dir / "risk_registry.json").exists()
        assert (output_dir / "yellow_highlight_inventory.json").exists()

    text_a = extract_docx_text(out_a / "insuracast_evidence_package.docx")
    text_b = extract_docx_text(out_b / "insuracast_evidence_package.docx")
    assert "Client Alpha Manufacturing" in text_a
    assert "Client Beta Services" not in text_a
    assert "Client Beta Services" in text_b
    assert "Client Alpha Manufacturing" not in text_b


def extract_docx_text(path: Path) -> str:
    document = Document(str(path))
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)
