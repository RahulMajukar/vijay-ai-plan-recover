from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from backend.app.config import Settings


class StorageService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def assessment_dir(self, company_id: str, assessment_id: str) -> Path:
        path = self.settings.storage_path / "tenants" / company_id / "assessments" / assessment_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    async def save_upload(self, file: UploadFile, company_id: str, assessment_id: str) -> Path:
        safe_name = Path(file.filename or f"upload-{uuid4().hex}").name
        target = self.assessment_dir(company_id, assessment_id) / "uploads" / safe_name
        target.parent.mkdir(parents=True, exist_ok=True)
        content = await file.read()
        target.write_bytes(content)
        return target
