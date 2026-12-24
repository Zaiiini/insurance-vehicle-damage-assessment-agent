"""Central configuration. Everything can be overridden with environment variables or a .env file."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:  # python-dotenv is optional
    pass

BASE_DIR = Path(__file__).resolve().parent


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    def __init__(self) -> None:
        # Storage
        self.DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data")).resolve()
        self.UPLOAD_DIR = self.DATA_DIR / "uploads"
        self.ANNOTATED_DIR = self.DATA_DIR / "annotated"
        self.REPORT_DIR = self.DATA_DIR / "reports"
        self.OUTBOX_DIR = self.DATA_DIR / "outbox"
        self.WEIGHTS_DIR = Path(os.getenv("WEIGHTS_DIR", BASE_DIR / "models" / "weights")).resolve()

        # Database
        self.DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{self.DATA_DIR / 'claims.db'}")
        self.is_sqlite = self.DATABASE_URL.startswith("sqlite")

        # API
        self.CORS_ORIGINS = [
            o.strip()
            for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")
            if o.strip()
        ]
        # Auth (session cookie)
        self.SESSION_COOKIE = os.getenv("SESSION_COOKIE", "claims_session")
        self.SESSION_DAYS = int(os.getenv("SESSION_DAYS", "7"))
        self.COOKIE_SECURE = _bool("COOKIE_SECURE", False)        # true in production (HTTPS only)
        self.ALLOW_SIGNUP = _bool("ALLOW_SIGNUP", True)           # claimants may create their own account
        # Staff (adjuster) sign-up needs this invite code; empty = staff sign-up switched off
        self.STAFF_SIGNUP_CODE = os.getenv("STAFF_SIGNUP_CODE", "").strip()
        # Optional: only these email domains may create staff accounts, e.g. "insurer.com,insurer.co.uk"
        self.STAFF_EMAIL_DOMAINS = [d.strip().lower().lstrip("@")
                                    for d in os.getenv("STAFF_EMAIL_DOMAINS", "").split(",") if d.strip()]

        self.MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "15"))
        self.MAX_PHOTOS_PER_CLAIM = int(os.getenv("MAX_PHOTOS_PER_CLAIM", "20"))
        self.ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

        # Models
        self.DAMAGE_MODEL_URL = os.getenv(
            "DAMAGE_MODEL_URL",
            "https://huggingface.co/abdullahg7/AUTOPS-yolo_models/resolve/main/V3.0.8.4.226/best.pt",
        )
        self.PARTS_MODEL_URL = os.getenv(
            "PARTS_MODEL_URL",
            "https://huggingface.co/shanexf/car-panel-yolo11s-seg-scratch/resolve/main/panel_best.pt",
        )
        self.DAMAGE_MODEL_PATH = self.WEIGHTS_DIR / "damage_yolo26s_seg.pt"
        self.PARTS_MODEL_PATH = self.WEIGHTS_DIR / "colcar_parts_yolo11m_seg.pt"
        self.DAMAGE_CONF = float(os.getenv("DAMAGE_CONF", "0.25"))
        self.PARTS_CONF = float(os.getenv("PARTS_CONF", "0.30"))
        self.IMGSZ = int(os.getenv("IMGSZ", "640"))
        self.PRELOAD_MODELS = _bool("PRELOAD_MODELS", False)
        # MOCK_MODELS=true runs the whole pipeline with fake detections (no torch, no downloads)
        self.MOCK_MODELS = _bool("MOCK_MODELS", False)
        self.ENABLE_OCR = _bool("ENABLE_OCR", True)
        self.BATCH_SIZE = int(os.getenv("BATCH_SIZE", "8"))                  # photos per YOLO forward pass
        # OCR shortcuts: stop scanning photos once a read is this confident
        self.PLATE_EARLY_STOP_CONF = float(os.getenv("PLATE_EARLY_STOP_CONF", "0.90"))
        self.VIN_EARLY_STOP_CONF = float(os.getenv("VIN_EARLY_STOP_CONF", "0.90"))
        # Skip VIN OCR on damage shots where body panels fill more than this share of the frame
        self.VIN_MAX_PANEL_COVERAGE = float(os.getenv("VIN_MAX_PANEL_COVERAGE", "0.35"))
        self.VIN_SCAN_ALL_PHOTOS = _bool("VIN_SCAN_ALL_PHOTOS", False)

        # Job queue / worker
        # false: run `python worker.py` next to the API (recommended). true: the API process also works jobs.
        self.EMBEDDED_WORKER = _bool("EMBEDDED_WORKER", False)
        self.WORKER_POLL_SECONDS = float(os.getenv("WORKER_POLL_SECONDS", "1.0"))
        self.JOB_STALE_MINUTES = float(os.getenv("JOB_STALE_MINUTES", "30"))  # running longer = worker died
        self.JOB_MAX_ATTEMPTS = int(os.getenv("JOB_MAX_ATTEMPTS", "2"))

        # Quality check thresholds
        self.MIN_IMAGE_SIDE = int(os.getenv("MIN_IMAGE_SIDE", "480"))
        self.MIN_BLUR_SCORE = float(os.getenv("MIN_BLUR_SCORE", "60"))      # variance of Laplacian
        self.MIN_BRIGHTNESS = float(os.getenv("MIN_BRIGHTNESS", "50"))      # mean gray 0-255
        self.MAX_BRIGHTNESS = float(os.getenv("MAX_BRIGHTNESS", "215"))

        # Matching / confidence
        self.MIN_PART_OVERLAP = float(os.getenv("MIN_PART_OVERLAP", "0.30"))  # share of damage inside a part
        self.MIN_MEAN_CONFIDENCE = float(os.getenv("MIN_MEAN_CONFIDENCE", "0.35"))
        self.MIN_PHOTOS_WHEN_NO_DAMAGE = int(os.getenv("MIN_PHOTOS_WHEN_NO_DAMAGE", "2"))

        # Help & contact details printed on the Safety & next steps PDF and the claim report.
        # Check these for your country / insurer. Empty values are left out of the PDFs.
        self.COMPANY_NAME = os.getenv("COMPANY_NAME", "Your insurance company")
        self.CLAIMS_HELPLINE = os.getenv("CLAIMS_HELPLINE", "")          # e.g. 0800-12345
        self.ROADSIDE_HELPLINE = os.getenv("ROADSIDE_HELPLINE", "")      # towing / breakdown
        self.HELPLINE_HOURS = os.getenv("HELPLINE_HOURS", "")            # e.g. Mon-Sat 9:00-18:00
        self.EMERGENCY_NUMBER = os.getenv("EMERGENCY_NUMBER", "1122")    # Rescue 1122 (Pakistan)
        self.POLICE_NUMBER = os.getenv("POLICE_NUMBER", "15")            # Police (Pakistan)
        self.HIGHWAY_POLICE_NUMBER = os.getenv("HIGHWAY_POLICE_NUMBER", "130")  # Motorway Police (Pakistan)
        self.APPEAL_DAYS = int(os.getenv("APPEAL_DAYS", "30"))           # days to ask for a review of a decision

        # Email
        self.SMTP_HOST = os.getenv("SMTP_HOST", "")
        self.SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
        self.SMTP_USER = os.getenv("SMTP_USER", "")
        self.SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
        # Default From = the login account (Gmail/Outlook reject mail "from" an address you don't own)
        self.SMTP_FROM = os.getenv("SMTP_FROM", "") or self.SMTP_USER or "claims@example.com"
        # Port 465 uses implicit SSL; 587/25 use STARTTLS
        self.SMTP_SSL = _bool("SMTP_SSL", self.SMTP_PORT == 465)

    def ensure_dirs(self) -> None:
        for d in (self.DATA_DIR, self.UPLOAD_DIR, self.ANNOTATED_DIR, self.REPORT_DIR,
                  self.OUTBOX_DIR, self.WEIGHTS_DIR):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
