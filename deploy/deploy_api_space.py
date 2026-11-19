"""Eşleştirme API'sini Hugging Face Spaces'e (Docker) yükler.

Ön koşul (bir kez):  hf auth login   (yazma izinli bir token ile)

Kullanım:
    python deploy/deploy_api_space.py <kullanici>/kariyerradar-api
    python deploy/deploy_api_space.py <kullanici>/kariyerradar-api --secrets

--secrets: Space'in gizli ayarlarını .env'den okuyup yükler (değerler ekrana yazılmaz):
    DATABASE_URL ← .env'deki SPACE_DATABASE_URL (yoksa NEON_DATABASE_URL)
    LLM_API_KEY, LLM_PROVIDER, LLM_MODEL ← .env

Space'e tüm repo değil, sadece API'nin ihtiyacı olan dosyalar gider.
"""

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent

# Space'teki yol → repodaki kaynak
FILES = {
    "Dockerfile": "docker/api.Dockerfile",
    "README.md": "deploy/hf_space_readme.md",
    "requirements-api.txt": "requirements-api.txt",
    "pipeline/seeds/skills.csv": "pipeline/seeds/skills.csv",
}
PACKAGES = ["scraper", "matching"]


def stage(target: Path) -> None:
    """Yüklenecek dosyaları geçici bir klasöre kopyalar."""
    for dest, src in FILES.items():
        (target / dest).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / src, target / dest)
    for package in PACKAGES:
        shutil.copytree(
            ROOT / package, target / package, ignore=shutil.ignore_patterns("__pycache__")
        )


def space_secrets() -> dict[str, str]:
    load_dotenv(ROOT / ".env")
    secrets = {
        "DATABASE_URL": os.getenv("SPACE_DATABASE_URL") or os.getenv("NEON_DATABASE_URL", ""),
        "LLM_API_KEY": os.getenv("LLM_API_KEY", ""),
        "LLM_PROVIDER": os.getenv("LLM_PROVIDER", "gemini"),
        "LLM_MODEL": os.getenv("LLM_MODEL", ""),
    }
    missing = [k for k in ("DATABASE_URL", "LLM_API_KEY") if not secrets[k]]
    if missing:
        sys.exit(f".env'de eksik: {', '.join(missing)}")
    return {k: v for k, v in secrets.items() if v}


def main() -> None:
    parser = argparse.ArgumentParser(description="API'yi Hugging Face Space'e yükle")
    parser.add_argument("repo_id", help="ör. kullaniciadi/kariyerradar-api")
    parser.add_argument("--secrets", action="store_true", help="gizli ayarları .env'den yükle")
    args = parser.parse_args()

    api = HfApi()
    print(f"Hesap: {api.whoami()['name']}")
    api.create_repo(args.repo_id, repo_type="space", space_sdk="docker", exist_ok=True)

    if args.secrets:
        for key, value in space_secrets().items():
            api.add_space_secret(args.repo_id, key, value)
        print("Gizli ayarlar yüklendi (değerler gösterilmez).")

    with tempfile.TemporaryDirectory() as tmp:
        stage(Path(tmp))
        api.upload_folder(
            repo_id=args.repo_id,
            repo_type="space",
            folder_path=tmp,
            commit_message="API'yi güncelle",
            delete_patterns=["scraper/**", "matching/**"],  # silinen dosyalar Space'te kalmasın
        )

    user, name = args.repo_id.split("/")
    print(f"Yüklendi: https://huggingface.co/spaces/{args.repo_id}")
    print(f"API adresi (derleme bitince): https://{user}-{name}.hf.space".lower())


if __name__ == "__main__":
    main()
