from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse

from backend.app.agents.orchestrator_agent import OrchestratorAgent
from backend.app.config import get_settings
from backend.app.data_access.local_repository import LocalRepository
from backend.app.schemas.report import AssessmentResponse, UploadResponse
from backend.app.services.storage_service import StorageService

settings = get_settings()
repository = LocalRepository(settings)
storage = StorageService(settings)
orchestrator = OrchestratorAgent(settings, repository)

app = FastAPI(title=settings.app_name, version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name}


@app.post("/api/upload", response_model=UploadResponse)
async def upload(
    essentials_json: UploadFile = File(...),
    iso_docx: UploadFile | None = File(None),
    dri_docx: UploadFile | None = File(None),
    bcp_options_xlsx: UploadFile | None = File(None),
    report_template: UploadFile | None = File(None),
    company_id: str = Form("company"),
) -> UploadResponse:
    assessment_id = uuid4().hex
    files: dict[str, str] = {}
    for key, file in {
        "essentials_json": essentials_json,
        "iso_docx": iso_docx,
        "dri_docx": dri_docx,
        "bcp_options_xlsx": bcp_options_xlsx,
        "report_template": report_template,
    }.items():
        if file:
            path = await storage.save_upload(file, company_id, assessment_id)
            files[key] = str(path)
    repository.save_assessment(
        assessment_id,
        company_id,
        company_id,
        {"status": "uploaded", "files": files, "assessment_id": assessment_id, "company_id": company_id},
    )
    return UploadResponse(assessment_id=assessment_id, company_id=company_id, files=files)


@app.post("/api/assess", response_model=AssessmentResponse)
async def assess(
    assessment_id: str | None = Form(None),
    company_id: str = Form("company"),
    essentials_json: UploadFile | None = File(None),
    iso_docx: UploadFile | None = File(None),
    dri_docx: UploadFile | None = File(None),
    bcp_options_xlsx: UploadFile | None = File(None),
    report_template: UploadFile | None = File(None),
) -> AssessmentResponse:
    assessment_id = assessment_id or uuid4().hex
    existing_payload = repository.get_assessment(assessment_id) if assessment_id else None
    if existing_payload and existing_payload.get("company_id"):
        company_id = existing_payload.get("company_id", company_id)
    base = storage.assessment_dir(company_id, assessment_id)
    upload_dir = base / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    files: dict[str, Path] = {}
    if existing_payload and existing_payload.get("files"):
        files.update({key: Path(value) for key, value in existing_payload["files"].items()})
    for key, file in {
        "essentials_json": essentials_json,
        "iso_docx": iso_docx,
        "dri_docx": dri_docx,
        "bcp_options_xlsx": bcp_options_xlsx,
        "report_template": report_template,
    }.items():
        if file:
            files[key] = await storage.save_upload(file, company_id, assessment_id)

    sample_dir = settings.project_root / "data" / "samples"
    standards_dir = settings.project_root / "data" / "standards"
    template_dir = settings.project_root / "data" / "templates"

    essentials_path = Path(files.get("essentials_json") or sample_dir / "json.txt")
    bcp_path = Path(files.get("bcp_options_xlsx") or sample_dir / "Plan and Recover BCP Data Options.xlsx")
    template_path = Path(files.get("report_template") or template_dir / "Report - InsuraCast Evidence Package.docx")

    if files.get("iso_docx") or files.get("dri_docx"):
        standards_dir = upload_dir / "standards"
        standards_dir.mkdir(exist_ok=True)
        for key in ["iso_docx", "dri_docx"]:
            if files.get(key):
                target = standards_dir / Path(files[key]).name
                if Path(files[key]) != target:
                    target.write_bytes(Path(files[key]).read_bytes())

    if not essentials_path.exists():
        raise HTTPException(status_code=400, detail="Essentials JSON is required.")

    orchestrator.run(
        essentials_json=essentials_path,
        bcp_xlsx=bcp_path if bcp_path.exists() else None,
        standards_dir=standards_dir,
        report_template=template_path if template_path.exists() else None,
        company_id=company_id,
        assessment_id=assessment_id,
    )
    return AssessmentResponse(
        assessment_id=assessment_id,
        status="complete",
        dashboard_url=f"/api/assessment/{assessment_id}/dashboard",
        report_url=f"/api/assessment/{assessment_id}/report/html",
    )


@app.post("/api/ingest/standards")
def ingest_standards() -> dict[str, int]:
    count = orchestrator.standards_agent.ingest(settings.project_root / "data" / "standards")
    return {"chunks": count}


@app.get("/api/assessment/{assessment_id}")
def get_assessment(assessment_id: str) -> dict:
    payload = repository.get_assessment(assessment_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    return payload


@app.get("/api/assessment/{assessment_id}/dashboard")
def get_dashboard(assessment_id: str) -> dict:
    payload = repository.get_assessment(assessment_id)
    if not payload or "result" not in payload:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    result = payload["result"]
    return {
        "assessment_id": assessment_id,
        "company_name": result["company_name"],
        "overall_readiness_score": result["overall_readiness_score"],
        "risk_level_label": result["risk_level_label"],
        "pillar_scores": result["pillar_scores"],
        "top_risks": result["risk_registry"][:5],
        "top_gaps": result["top_gaps"][:5],
        "underwriting_summary": result["underwriting_summary"],
    }


@app.get("/api/assessment/{assessment_id}/risk-registry")
def get_risk_registry(assessment_id: str) -> list[dict]:
    payload = repository.get_assessment(assessment_id)
    if not payload or "result" not in payload:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    return payload["result"]["risk_registry"]


@app.get("/api/assessment/{assessment_id}/report/html", response_class=HTMLResponse)
def get_report_html(assessment_id: str) -> HTMLResponse:
    payload = repository.get_assessment(assessment_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    html_path = Path(payload["artifacts"]["html_path"])
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/api/assessment/{assessment_id}/report/docx")
def get_report_docx(assessment_id: str) -> FileResponse:
    return _artifact_response(assessment_id, "docx_path", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")


@app.get("/api/assessment/{assessment_id}/report/pdf")
def get_report_pdf(assessment_id: str) -> FileResponse:
    return _artifact_response(assessment_id, "pdf_path", "application/pdf")


@app.get("/api/final-report/html", response_class=HTMLResponse)
def get_final_report_html() -> HTMLResponse:
    path = _final_report_path("InsuraCast_Evidence_Package.html")
    return HTMLResponse(path.read_text(encoding="utf-8"))


@app.get("/api/final-report/docx")
def get_final_report_docx() -> FileResponse:
    path = _final_report_path("InsuraCast_Evidence_Package.docx")
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=path.name,
    )


@app.get("/api/final-report/pdf")
def get_final_report_pdf() -> FileResponse:
    path = _final_report_path("InsuraCast_Evidence_Package.pdf")
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@app.get("/api/final-report/zip")
def get_final_report_zip() -> FileResponse:
    path = _final_report_path("InsuraCast_Evidence_Package.zip")
    return FileResponse(path, media_type="application/zip", filename=path.name)


def _artifact_response(assessment_id: str, key: str, media_type: str) -> FileResponse:
    payload = repository.get_assessment(assessment_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    path = Path(payload["artifacts"].get(key) or "")
    if not path.exists():
        raise HTTPException(status_code=404, detail="Artifact not found.")
    download_name = path.name.replace(" ", "_")
    return FileResponse(path, media_type=media_type, filename=download_name)


def _final_report_path(filename: str) -> Path:
    path = settings.project_root / "final_reports" / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Final report artifact not found: {filename}")
    return path
