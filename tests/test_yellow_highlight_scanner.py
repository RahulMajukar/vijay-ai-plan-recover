from pathlib import Path

from backend.services.report_template_scanner import ReportTemplateScanner


ROOT = Path(__file__).resolve().parents[1]


def test_yellow_highlights_are_detected():
    template = ROOT / "data" / "templates" / "Report - InsuraCast Evidence Package.docx"
    inventory = ReportTemplateScanner().scan(template)

    assert inventory.item_count > 0
    assert any(item.location_type == "paragraph" for item in inventory.items)
    assert any(item.location_type == "table_cell" for item in inventory.items)
    assert any("Syracuse Precision Components" in item.existing_highlighted_text for item in inventory.items)


def test_yellow_highlight_inventory_can_be_written(tmp_path):
    template = ROOT / "data" / "templates" / "Report - InsuraCast Evidence Package.docx"
    scanner = ReportTemplateScanner()
    inventory = scanner.scan(template)
    output = scanner.write_inventory(inventory, tmp_path / "yellow_highlight_inventory.json")

    assert output.exists()
    assert "source_data_needed" in output.read_text(encoding="utf-8")
