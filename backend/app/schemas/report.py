from pydantic import BaseModel


class ReportArtifact(BaseModel):
    assessment_id: str
    html_path: str
    docx_path: str
    pdf_path: str | None = None


class UploadResponse(BaseModel):
    assessment_id: str
    company_id: str
    files: dict[str, str]


class AssessmentResponse(BaseModel):
    assessment_id: str
    status: str
    dashboard_url: str
    report_url: str
