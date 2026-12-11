import os
import sys
import subprocess
import time
import shutil
import argparse
from pathlib import Path
from config import paths
from .storage_io import bind, digest, encoded, lock, records, write_json
from .merge import merge_scraper_results
from restaurant.queries import build_full_query_list
from restaurant.identity import operational_key as extract_unique_key

# Cấu hình hiển thị UTF-8 trên Windows Terminal
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        pass

DEFAULT_RESTAURANT_SCRIPT = paths.ROOT / "map_scraper_restaurant.py"

def split_list(lst, n):
    """Chia danh sách thành n phần bằng nhau"""
    k, m = divmod(len(lst), n)
    return [lst[i*k+min(i, m):(i+1)*k+min(i+1, m)] for i in range(n)]


# ==================== QUẢN LÝ PROFILE ĐĂNG NHẬP MULTI-WORKER ====================
MASTER_PROFILE_DIR = paths.PROFILE
WORKER_PROFILES_ROOT = paths.WORKER_PROFILES
PROFILE_IGNORE_PATTERNS = shutil.ignore_patterns(
    "Cache",
    "Code Cache",
    "GPUCache",
    "GrShaderCache",
    "ShaderCache",
    "DawnGraphiteCache",
    "DawnWebGPUCache",
    "Crashpad",
    "Singleton*",
    "*.lock",
    "lockfile",
)


def is_master_profile_activated():
    return os.path.exists(MASTER_PROFILE_DIR / ".activated")


def prepare_worker_profile(worker_idx):
    """Chuẩn bị profile riêng cho từng worker.
    - Nếu chỉ cần đồng bộ từ master: chỉ copy khi worker chưa tồn tại hoặc master vừa được kích hoạt lại.
    - Giữ lại profile worker giữa các lần chạy để không làm mất cookies/trạng thái đã chọn tài khoản.
    """
    master_dir = MASTER_PROFILE_DIR
    master_flag = os.path.join(master_dir, ".activated")
    worker_dir = WORKER_PROFILES_ROOT / f"worker_{worker_idx}"
    worker_flag = os.path.join(worker_dir, ".activated")
    os.makedirs(os.path.dirname(worker_dir), exist_ok=True)

    need_sync = not os.path.exists(worker_dir) or not os.path.exists(worker_flag)
    if not need_sync and os.path.exists(master_flag) and os.path.exists(worker_flag):
        if os.path.getmtime(master_flag) > os.path.getmtime(worker_flag):
            need_sync = True

    if need_sync:
        if os.path.exists(worker_dir):
            shutil.rmtree(worker_dir, ignore_errors=True)
        shutil.copytree(master_dir, worker_dir, ignore=PROFILE_IGNORE_PATTERNS, dirs_exist_ok=True)
    return worker_dir


# ==================== PHẦN 1: QUẢN LÝ CÀO MAPS (SCRAPE) ====================
def run_scrape(target_type, num_workers, show_browser, max_results=10000, custom_output=None, use_auth=True):
    if target_type != "restaurant":
        raise ValueError("Chế độ này đã ngừng hỗ trợ.")
    paths.check_layout()
    with lock(paths.RUNTIME / "run.lock"):
        return _run(num_workers, show_browser, max_results, custom_output, use_auth)


def _run(num_workers, show_browser, max_results, custom_output, use_auth):
    target_type = "restaurant"
    script_name = DEFAULT_RESTAURANT_SCRIPT
    paths.check_layout()
    main_file = paths.output_path(custom_output)
    label = "NHÀ HÀNG"

    print("=" * 60)
    print(f"  BẮT ĐẦU QUÉT {label} TỪ GOOGLE MAPS")
    print(f"  Script sử dụng: '{script_name}'")
    print(f"  Tệp dữ liệu đích: '{main_file}'")
    print("=" * 60)

    # Lấy toàn bộ danh sách query
    all_queries = build_full_query_list()
    print(f"[*] Tổng số search queries {label.lower()}: {len(all_queries)}")

    target = Path(main_file).resolve()
    if target.is_relative_to(paths.RUNTIME):
        raise ValueError("Output overlaps the runtime directory")
    if target.exists():
        records(target.read_bytes())
    manifest = {"version": 1, "queries": digest(encoded(all_queries)), "output": str(target),
                "workers": num_workers, "max_results": max_results, "auth": use_auth,
                "show": show_browser, "business": "restaurant-v1"}
    has_state = any(p for directory in (paths.FLAGS, paths.LINKS, paths.WORKERS)
                    for p in directory.iterdir() if not p.name.endswith(".lock"))
    bind(paths.RUNTIME / "session.json", manifest, has_state)
    if not target.exists() and any(paths.WORKERS.glob("*.merged")):
        raise ValueError("Missing published output for an existing session")

    # Chia query cho các worker
    query_parts = split_list(all_queries, num_workers)
    processes = []
    worker_files = []

    # Tạo thư mục output cho worker data
    auth_active = False
    if use_auth:
        if is_master_profile_activated():
            auth_active = True
            print(f"[*] Phát hiện tài khoản Google đã kích hoạt tại '{MASTER_PROFILE_DIR}/'. Sẽ nhân bản profile cho {num_workers} worker(s).")
        else:
            print("\n" + "=" * 60)
            print(f"[!] Chưa kích hoạt tài khoản Google (thiếu '{MASTER_PROFILE_DIR}/.activated').")
            print("    Đăng nhập tài khoản thật giúp Google Maps hiển thị nhiều dữ liệu hơn.")
            print("=" * 60)
            try:
                ans = input("Mở trình duyệt để đăng nhập tài khoản Google ngay bây giờ? [Y/n] (mặc định Y): ").strip().lower()
            except (KeyboardInterrupt, EOFError):
                ans = "n"

            if ans in ("", "y", "yes", "co", "1"):
                login_script = paths.ROOT / "login_account.py"
                if os.path.exists(login_script):
                    subprocess.run([sys.executable, login_script])
                    if is_master_profile_activated():
                        auth_active = True
                        print(f"[*] Kích hoạt thành công! Sẽ nhân bản profile cho {num_workers} worker(s).")
                    else:
                        print("[!] Chưa hoàn tất kích hoạt. Tạm thời chạy bằng trình duyệt trắng.")
                else:
                    print(f"[!] Không tìm thấy '{login_script}'. Tạm thời chạy bằng trình duyệt trắng.")
            else:
                print("[*] Bỏ qua đăng nhập. Tạm thời chạy bằng trình duyệt trắng.")

    print(f"[*] Đang khởi chạy {num_workers} tiến trình cào {label.lower()} song song...")
    for idx, queries in enumerate(query_parts):
        # Đảo ngược thứ tự cho các worker lẻ để quét xen kẽ ngược-xuôi
        if idx % 2 == 1:
            queries = queries[::-1]

        queries_file = paths.RUNTIME / f"map_queries_{target_type}_{idx + 1}.json"
        output_file = os.path.join(paths.WORKERS, f"data-scraper-{target_type}-{idx + 1}.json")

        write_json(queries_file, queries)

        # Worker owns its marker and resets it under its output lock.
        worker_files.append((output_file, queries_file))

        # Command khởi chạy worker
        cmd = [sys.executable, script_name, output_file, queries_file, main_file, str(max_results)]
        if auth_active:
            if num_workers == 1:
                worker_profile_dir = MASTER_PROFILE_DIR
            else:
                worker_profile_dir = prepare_worker_profile(idx + 1)
            cmd.append(f"--profile-dir={worker_profile_dir}")
        elif not use_auth:
            cmd.append("--no-auth")
        if show_browser:
            cmd.append("--show-browser")

        p = subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == 'win32' else 0)
        processes.append(p)
        print(f"    - Worker {idx + 1} chạy với query: {queries_file} -> {output_file}")
        time.sleep(2)

    print(f"\n[*] Đang giám sát các worker cào {label.lower()}... (Nhấn Ctrl+C để dừng và gộp ngay)")
    try:
        while True:
            all_done = True
            status_strs = []
            for idx, p in enumerate(processes):
                poll = p.poll()
                if poll is None:
                    all_done = False
                    status_strs.append(f"Worker {idx+1}: Đang chạy")
                else:
                    status_strs.append(f"Worker {idx+1}: Xong (Exit:{poll})")

            print(f"[{time.strftime('%H:%M:%S')}] " + " | ".join(status_strs))
            if all_done:
                break
            time.sleep(15)
    except KeyboardInterrupt:
        print("\n[!] Dừng cào sớm theo yêu cầu. Đang tắt các tiến trình...")
        for p in processes:
            try:
                p.terminate()
            except Exception:
                pass

        raise
    if any(p.returncode != 0 for p in processes):
        raise RuntimeError("Worker không thành công; giữ nguyên nguồn và checkpoint.")
    if not all(Path(w + ".done").is_file() for w, _ in worker_files):
        raise RuntimeError("Worker chưa hoàn tất; giữ nguồn để resume.")
    merge_scraper_results(worker_files, main_file, extract_unique_key, label)


def main():
    if sys.argv[1:2] == ["--sqlite"]:
        from .coordinator import cli
        raise SystemExit(cli(sys.argv[2:]))
    parser = argparse.ArgumentParser(description="Thu thập nhà hàng từ Google Maps.", epilog="Chế độ SQLite: run.py --sqlite --help", allow_abbrev=False)
    parser.add_argument("--scrape", action="store_true", help="Quét Google Maps")
    parser.add_argument("--restaurant", action="store_true", help="Chọn bộ cào nhà hàng")
    parser.add_argument("--type", action="append", metavar="restaurant", help="Tương thích với --type restaurant")
    parser.add_argument("--hotel", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--harvest", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--workers", type=int, default=2, help="Số worker (mặc định 2)")
    parser.add_argument("--show", action="store_true", help="Hiện cửa sổ Chromium")
    parser.add_argument("--no-auth", action="store_true", help="Dùng browser trắng")
    parser.add_argument("--max-results", type=int, help="Giới hạn hiện hành theo worker")
    parser.add_argument("--output", help="File tổng nhà hàng")
    parser.add_argument("--queue-trial", metavar="DIR", help="Chạy hàng đợi SQLite bằng fixture ngoại tuyến")
    args = parser.parse_args()
    types = args.type or []
    if args.hotel or "hotel" in types or args.harvest:
        parser.error("Bộ cào khách sạn và Harvest Email đã ngừng hỗ trợ.")
    if any(value != "restaurant" for value in types):
        parser.error("--type chỉ hỗ trợ restaurant.")
    if args.queue_trial is not None:
        if args.scrape or args.show or args.max_results is not None or args.workers < 1:
            parser.error("Queue trial requires positive workers and offline mode")
        from restaurant.queue_trial import run_trial
        return run_trial(args.queue_trial, args.workers, build_full_query_list(), args.output)
    if not (args.restaurant or types):
        parser.error("Chọn --restaurant để bắt đầu quét nhà hàng.")
    if args.workers < 1:
        print("[!] Số lượng workers phải lớn hơn hoặc bằng 1. Đặt về mặc định: 2")
        args.workers = 2
    run_scrape("restaurant", args.workers, args.show, 100000 if args.max_results is None else args.max_results, args.output, use_auth=not args.no_auth)
