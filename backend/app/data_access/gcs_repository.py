from pathlib import Path


class GCSRepository:
    """Placeholder for production storage.

    The service layer uses this shape so local files can later move to GCS
    without changing agents, scoring, or report generation.
    """

    def __init__(self, bucket_name: str):
        self.bucket_name = bucket_name

    def upload_file(self, local_path: Path, destination: str) -> str:  # pragma: no cover - integration stub
        raise NotImplementedError("Configure google-cloud-storage and service account credentials for GCS uploads.")
