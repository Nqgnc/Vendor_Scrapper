"""Project layout shared by the CLI, workers and local tools."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MASTER = DATA / "data_restaurants.json"
RUNTIME = ROOT / "runtime"
FLAGS = RUNTIME / "Flag_Worker"
LINKS = RUNTIME / "links_workers"
WORKERS = RUNTIME / "crawl_data"
PROFILE = RUNTIME / "chrome_profile_master"
WORKER_PROFILES = RUNTIME / "chrome_profiles"


def output_path(name):
    path = ROOT / (name or MASTER)
    if path == ROOT / MASTER.name:
        return str(MASTER)
    for directory in (WORKERS, FLAGS, LINKS):
        legacy = ROOT / directory.name
        if path.is_relative_to(legacy):
            return str(directory / path.relative_to(legacy))
    return str(path)


def check_layout():
    """Require the migrated layout before writing any work or progress."""
    for directory in (DATA, FLAGS, LINKS, WORKERS):
        if not directory.is_dir():
            raise SystemExit(f"Thiếu thư mục {directory}. Kiểm tra vị trí dữ liệu trước khi chạy.")
    for old in (MASTER, FLAGS, LINKS, WORKERS, PROFILE, WORKER_PROFILES):
        if (ROOT / old.name).exists():
            raise SystemExit(f"Còn đường dẫn cũ {ROOT / old.name}. Kiểm tra trước khi chạy.")
