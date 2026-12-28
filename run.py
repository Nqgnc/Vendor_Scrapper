import json
import os
import sys
import subprocess
import time
import shutil
import re
import argparse
import importlib.util

# Cấu hình hiển thị UTF-8 trên Windows Terminal
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        pass

# Cấu hình mặc định cho từng loại hình
DEFAULT_HOTEL_FILE = "data.json"
DEFAULT_HOTEL_SCRIPT = "map_scraper_hanoi_spa.py"

DEFAULT_RESTAURANT_FILE = "data_restaurants.json"
DEFAULT_RESTAURANT_SCRIPT = "map_scraper_restaurant.py"

EMAIL_HARVESTER_SCRIPT = "email_harvester_v3.py"
LOCK_WAIT_TIMEOUT = 300      # tối đa 5 phút chờ lock được nhả trước khi bỏ cuộc
LOCK_POLL_INTERVAL = 5

# Mã thoát chuẩn hóa để Terminal chính phân biệt rạch ròi giữa Xả RAM và Người dùng dừng
EXIT_CODE_COMPLETED = 0
EXIT_CODE_CYCLE_RESET = 10
EXIT_CODE_USER_STOP = 130
MAX_CONSECUTIVE_CRASHES = 3


# ==================== KHÓA GHI DỮ LIỆU AN TOÀN ====================
def acquire_file_lock(filepath, wait=True):
    """Cố gắng tạo file .lock tương ứng với filepath. Trả về True nếu giữ được khóa."""
    lock_file = filepath + ".lock"
    waited = 0
    while os.path.exists(lock_file):
        if not wait:
            return False
        if waited == 0:
            print(f"[!] '{filepath}' đang bị khóa bởi tiến trình khác (vd clean_data.py đang chạy). "
                  f"Đợi tối đa {LOCK_WAIT_TIMEOUT}s để merge an toàn...")
        if waited >= LOCK_WAIT_TIMEOUT:
            print(f"[!] Hết thời gian chờ khóa '{lock_file}'. BỎ merge lần này để tránh ghi đè dữ liệu.")
            print("    Dữ liệu worker vẫn còn nguyên trên đĩa, chạy lại lệnh này sau khi tiến trình kia xong.")
            return False
        time.sleep(LOCK_POLL_INTERVAL)
        waited += LOCK_POLL_INTERVAL
    try:
        with open(lock_file, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
        return True
    except Exception as e:
        print(f"[!] Không tạo được file khóa '{lock_file}': {e}")
        return False


def release_file_lock(filepath):
    """Xóa file .lock sau khi hoàn thành thao tác ghi."""
    lock_file = filepath + ".lock"
    try:
        if os.path.exists(lock_file):
            os.remove(lock_file)
    except Exception:
        pass


# ==================== NẠP MODULE SCRAPER ĐỘNG ====================
def load_maps_scraper_module(script_name):
    script_path = os.path.join(os.getcwd(), script_name)
    if os.path.exists(script_path):
        spec = importlib.util.spec_from_file_location("mapscraper_mod", script_path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    return None


def get_extract_key_func(scraper_mod=None):
    if scraper_mod and hasattr(scraper_mod, "extract_unique_key"):
        return scraper_mod.extract_unique_key
    # Fallback dự phòng
    def extract_unique_key(url):
        if not url:
            return ""
        match = re.search(r'place_id=([^&]+)', url)
        return match.group(1) if match else url
    return extract_unique_key


def split_list(lst, n):
    """Chia danh sách thành n phần bằng nhau"""
    k, m = divmod(len(lst), n)
    return [lst[i*k+min(i, m):(i+1)*k+min(i+1, m)] for i in range(n)]


def prompt_target_type(action_name="cào Maps"):
    """Hiển thị menu tương tác để người dùng chọn loại hình nếu chưa truyền qua cờ lệnh."""
    print("\n" + "=" * 60)
    print(f"  BẠN MUỐN CHỌN LOẠI ĐỊA ĐIỂM NÀO ĐỂ {action_name.upper()}?")
    print(f"  [1] Khách sạn / Lưu trú (Dùng '{DEFAULT_HOTEL_SCRIPT}' -> '{DEFAULT_HOTEL_FILE}')")
    print(f"  [2] Nhà hàng / Ẩm thực  (Dùng '{DEFAULT_RESTAURANT_SCRIPT}' -> '{DEFAULT_RESTAURANT_FILE}')")
    print("=" * 60)
    try:
        choice = input("Nhập lựa chọn [1 hoặc 2] (mặc định 1): ").strip()
        if choice == "2":
            return "restaurant"
        return "hotel"
    except (KeyboardInterrupt, EOFError):
        print("\n[!] Mặc định chọn Khách sạn.")
        return "hotel"


def prompt_scrape_step():
    """Hiển thị menu chọn quy trình cào Maps (Bước 1, Bước 2 hoặc Cơ chế 3 luân phiên)."""
    print("\n" + "=" * 60)
    print("  BẠN MUỐN THỰC HIỆN QUY TRÌNH NÀO?")
    print("  [1] Cào Links địa điểm theo Query từ Google Maps (Bước 1)")
    print("  [2] Cào Thông tin chi tiết từ bộ Links đã có (Bước 2)")
    print("  [3] Cơ chế 3: Luân phiên Bước 1 <-> Bước 2 (300 queries -> Cào chi tiết -> Tự gộp -> Lặp lại)")
    print("=" * 60)
    try:
        choice = input("Nhập lựa chọn [1, 2 hoặc 3] (mặc định 1): ").strip()
        if choice == "2":
            return 2, 1
        if choice == "3":
            print("\n  Bạn muốn Cơ chế 3 bắt đầu từ bước nào?")
            print("  [1] Bắt đầu từ Bước 1 (Cào 300 queries -> sang Bước 2) [Mặc định]")
            print("  [2] Bắt đầu từ Bước 2 (Cào nốt links đang có -> sang Bước 1)")
            sub_choice = input("  Chọn [1 hoặc 2] (mặc định 1): ").strip()
            return 3, (2 if sub_choice == "2" else 1)
        return 1, 1
    except (KeyboardInterrupt, EOFError):
        print("\n[!] Mặc định chọn [1] Cào Links.")
        return 1, 1


# ==================== QUẢN LÝ PROFILE ĐĂNG NHẬP MULTI-WORKER ====================
MASTER_PROFILE_DIR = "chrome_profile_master"
WORKER_PROFILES_ROOT = "chrome_profiles"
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
CACHE_CLEAN_DIRS = [
    "Cache",
    "Code Cache",
    "GPUCache",
    "GrShaderCache",
    "ShaderCache",
    "DawnGraphiteCache",
    "DawnWebGPUCache",
]


def clean_all_worker_caches():
    """Dọn sạch các thư mục Cache rác trong toàn bộ chrome_profiles/worker_* sau khi các worker đã dừng."""
    if not os.path.isdir(WORKER_PROFILES_ROOT):
        return 0
    freed_bytes = 0
    for w_name in os.listdir(WORKER_PROFILES_ROOT):
        w_dir = os.path.join(WORKER_PROFILES_ROOT, w_name)
        def_dir = os.path.join(w_dir, "Default")
        if not os.path.isdir(def_dir):
            continue
        for c_name in CACHE_CLEAN_DIRS:
            target = os.path.join(def_dir, c_name)
            if os.path.isdir(target):
                try:
                    for dp, _, fns in os.walk(target):
                        for fn in fns:
                            try:
                                freed_bytes += os.path.getsize(os.path.join(dp, fn))
                            except OSError:
                                pass
                    shutil.rmtree(target, ignore_errors=True)
                except Exception:
                    pass
    if freed_bytes > 0:
        print(f"[*] 🧹 Đã tự động dọn {freed_bytes / (1024 * 1024):.1f} MB cache trình duyệt trong '{WORKER_PROFILES_ROOT}/' (giữ nguyên đăng nhập).")
    return freed_bytes


def is_master_profile_activated():
    return os.path.exists(os.path.join(os.getcwd(), MASTER_PROFILE_DIR, ".activated"))


def prepare_worker_profile(worker_idx):
    """Chuẩn bị profile riêng cho từng worker.
    - Nếu chỉ cần đồng bộ từ master: chỉ copy khi worker chưa tồn tại hoặc master vừa được kích hoạt lại.
    - Giữ lại profile worker giữa các lần chạy để không làm mất cookies/trạng thái đã chọn tài khoản.
    """
    master_dir = os.path.join(os.getcwd(), MASTER_PROFILE_DIR)
    master_flag = os.path.join(master_dir, ".activated")
    worker_dir = os.path.join(os.getcwd(), WORKER_PROFILES_ROOT, f"worker_{worker_idx}")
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
def check_links_exist_for_step2(target_type, num_workers):
    """Kiểm tra xem trong links_workers/ đã có file links hợp lệ (khác rỗng) cho Bước 2 chưa."""
    links_folder = "links_workers"
    total_links = 0
    found_files = []
    for idx in range(num_workers):
        w_id = idx + 1
        if target_type == "restaurant":
            lf = os.path.join(links_folder, f"links_restaurant_worker{w_id}.json")
        else:
            lf = os.path.join(links_folder, f"links_worker{w_id}.json")
        if os.path.exists(lf):
            try:
                with open(lf, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list) and len(data) > 0:
                    total_links += len(data)
                    found_files.append((lf, len(data)))
            except Exception:
                pass
    return total_links, found_files


def get_worker_flag_progress(target_type, worker_idx, step_mode):
    """Đọc vị trí tiến độ hiện tại trong Flag_Worker để kiểm tra worker có nhúc nhích sau khi crash hay không."""
    w_id = worker_idx + 1
    if target_type == "restaurant":
        flag_path = os.path.join("Flag_Worker", f"flag_restaurant_worker{w_id}.json")
    else:
        flag_path = os.path.join("Flag_Worker", f"flag_worker{w_id}.json")
    if not os.path.exists(flag_path):
        return -1
    try:
        with open(flag_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if step_mode == 1:
            return data.get("step_1", {}).get("last_query_index", -1)
        return data.get("step_2", {}).get("last_link_index", -1)
    except Exception:
        return -1


def run_scrape(target_type, num_workers, show_browser, max_results=500000, custom_output=None, use_auth=True, step_mode=None, start_step=1):
    if target_type == "restaurant":
        script_name = DEFAULT_RESTAURANT_SCRIPT
        main_file = custom_output or DEFAULT_RESTAURANT_FILE
        label = "NHÀ HÀNG"
    else:
        script_name = DEFAULT_HOTEL_SCRIPT
        main_file = custom_output or DEFAULT_HOTEL_FILE
        label = "KHÁCH SẠN"

    if step_mode not in (1, 2, 3):
        step_mode, start_step = prompt_scrape_step()

    step_label = (
        "BƯỚC 1 - CÀO LINKS TỪ QUERY" if step_mode == 1 else
        "BƯỚC 2 - CÀO THÔNG TIN CHI TIẾT TỪ LINKS" if step_mode == 2 else
        f"CƠ CHẾ 3 - LUÂN PHIÊN BƯỚC 1 <-> BƯỚC 2 (Bắt đầu từ Bước {start_step})"
    )

    print("=" * 60)
    print(f"  BẮT ĐẦU QUÉT {label} TỪ GOOGLE MAPS")
    print(f"  Quy trình: {step_label}")
    print(f"  Script sử dụng: '{script_name}'")
    if step_mode in (2, 3):
        print(f"  Tệp dữ liệu đích: '{main_file}'")
    print("=" * 60)

    if step_mode == 2:
        total_links, found_files = check_links_exist_for_step2(target_type, num_workers)
        if total_links == 0:
            print("\n" + "=" * 60)
            print("  [!] KHÔNG THỂ THỰC HIỆN BƯỚC 2 (CÀO THÔNG TIN CHI TIẾT)")
            print("  Lý do: Chưa có bộ links nào trong thư mục 'links_workers/' (hoặc file rỗng).")
            print("  ➜ Vui lòng chạy quy trình [1] (Cào Links) trước để thu thập links!")
            print("=" * 60)
            return
        print(f"[*] Đã tìm thấy tổng cộng {total_links} links sẵn sàng cào chi tiết:")
        for lf, cnt in found_files:
            print(f"    - {lf}: {cnt} links")

    scraper_mod = load_maps_scraper_module(script_name)
    if not scraper_mod:
        print(f"[!] Không tìm thấy script '{script_name}' để quét Maps.")
        return

    extract_key = get_extract_key_func(scraper_mod)

    if step_mode in (1, 3):
        # Lấy toàn bộ danh sách query cho Bước 1 / Cơ chế 3
        all_queries = scraper_mod.build_full_query_list()
        print(f"[*] Tổng số search queries {label.lower()}: {len(all_queries)}")
        query_parts = split_list(all_queries, num_workers)
    else:
        query_parts = [[] for _ in range(num_workers)]

    processes = []
    worker_files = []

    # Tạo thư mục output cho worker data
    crawl_data_folder = "crawl_data"
    links_workers_folder = "links_workers"
    flags_workers_folder = "Flag_Worker"
    os.makedirs(crawl_data_folder, exist_ok=True)
    os.makedirs(links_workers_folder, exist_ok=True)
    os.makedirs(flags_workers_folder, exist_ok=True)
    stop_signal_file = os.path.join(crawl_data_folder, ".stop_signal")
    if os.path.exists(stop_signal_file):
        try:
            os.remove(stop_signal_file)
        except Exception:
            pass
    print(f"[*] Đã xác nhận các thư mục: '{crawl_data_folder}/', '{links_workers_folder}/', '{flags_workers_folder}/'")

    auth_active = False
    if use_auth and target_type == "restaurant":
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
                login_script = os.path.join(os.getcwd(), "login_account.py")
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

    # Chuẩn bị danh sách query & cấu hình cố định cho từng worker trước khi vào vòng lặp tự động
    all_worker_configs = []
    for idx, queries in enumerate(query_parts):
        output_file = os.path.join(crawl_data_folder, f"data-scraper-{target_type}-{idx + 1}.json")
        if step_mode in (1, 3):
            # Đảo ngược thứ tự cho các worker lẻ để quét xen kẽ ngược-xuôi
            if idx % 2 == 1:
                queries = queries[::-1]
            queries_file = f"map_queries_{target_type}_{idx + 1}.json"
            with open(queries_file, "w", encoding="utf-8") as f:
                json.dump(queries, f, ensure_ascii=False, indent=2)
        else:
            queries_file = ""

        worker_profile_dir = None
        if auth_active:
            if num_workers == 1:
                worker_profile_dir = os.path.join(os.getcwd(), MASTER_PROFILE_DIR)
            else:
                worker_profile_dir = prepare_worker_profile(idx + 1)

        all_worker_configs.append({
            "idx": idx,
            "output_file": output_file,
            "queries_file": queries_file,
            "profile_dir": worker_profile_dir,
        })

    active_indices = list(range(num_workers))
    crash_streaks = {idx: 0 for idx in range(num_workers)}
    user_stopped = False
    cycle_num = 1

    while active_indices and not user_stopped:
        # Dọn tín hiệu dừng mềm cũ trước khi bắt đầu chu kỳ mới
        if os.path.exists(stop_signal_file):
            try:
                os.remove(stop_signal_file)
            except Exception:
                pass

        processes = []
        cycle_worker_files = []
        cycle_prev_progress = {}

        print(f"\n[*] === CHU KỲ #{cycle_num}: Đang khởi chạy {len(active_indices)} worker(s) cào {label.lower()} ===")
        for idx in active_indices:
            cfg = all_worker_configs[idx]
            output_file = cfg["output_file"]
            queries_file = cfg["queries_file"]
            worker_profile_dir = cfg["profile_dir"]
            cycle_prev_progress[idx] = get_worker_flag_progress(target_type, idx, step_mode)

            done_marker = output_file + ".done"
            if os.path.exists(done_marker):
                try:
                    os.remove(done_marker)
                except Exception:
                    pass

            cycle_worker_files.append((output_file, queries_file))

            cmd = [sys.executable, script_name, output_file, queries_file, main_file, str(max_results), f"--step={step_mode}"]
            if step_mode == 3:
                cmd.append(f"--start-step={start_step}")
                cmd.append(f"--merge-target={main_file}")
            if auth_active and worker_profile_dir:
                cmd.append(f"--profile-dir={worker_profile_dir}")
            elif not use_auth and target_type == "restaurant":
                cmd.append("--no-auth")
            if show_browser:
                cmd.append("--show-browser")

            p = subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == 'win32' else 0)
            processes.append((idx, p))
            if step_mode == 1:
                print(f"    - Worker {idx + 1} [Bước 1 - Cào Links] query: {queries_file} -> links_workers/")
            elif step_mode == 3:
                print(f"    - Worker {idx + 1} [Cơ chế 3 - Bắt đầu Bước {start_step}] query: {queries_file} -> tự gộp '{main_file}'")
            else:
                print(f"    - Worker {idx + 1} [Bước 2 - Cào Chi Tiết] -> {output_file}")
            time.sleep(2)

        if step_mode == 1:
            print(f"\n[*] [Chu kỳ #{cycle_num}] Đang giám sát các worker CÀO LINKS... (Nhấn Ctrl+C để dừng hẳn)")
        elif step_mode == 3:
            print(f"\n[*] [Chu kỳ #{cycle_num}] Đang giám sát các worker CƠ CHẾ 3 (Luân phiên)... (Nhấn Ctrl+C để dừng hẳn)")
        else:
            print(f"\n[*] [Chu kỳ #{cycle_num}] Đang giám sát các worker CÀO CHI TIẾT... (Nhấn Ctrl+C để dừng hẳn)")

        exit_codes = {}
        try:
            while True:
                all_done = True
                status_strs = []
                for idx, p in processes:
                    poll = p.poll()
                    if poll is None:
                        all_done = False
                        ram_marker = all_worker_configs[idx]["output_file"] + ".ram_clean"
                        if os.path.exists(ram_marker):
                            try:
                                with open(ram_marker, "r", encoding="utf-8") as rf:
                                    phase = rf.read().strip()
                                status_strs.append(f"Worker {idx+1}: Đang xả RAM ({phase})")
                            except Exception:
                                status_strs.append(f"Worker {idx+1}: Đang xả RAM")
                        else:
                            status_strs.append(f"Worker {idx+1}: Đang chạy")
                    else:
                        exit_codes[idx] = poll
                        if poll == EXIT_CODE_CYCLE_RESET:
                            status_strs.append(f"Worker {idx+1}: Xả RAM (Exit:{poll})")
                        elif poll == EXIT_CODE_USER_STOP:
                            status_strs.append(f"Worker {idx+1}: Người dùng dừng (Exit:{poll})")
                        else:
                            status_strs.append(f"Worker {idx+1}: Xong (Exit:{poll})")

                print(f"[{time.strftime('%H:%M:%S')}] " + " | ".join(status_strs))

                # Nếu có bất kỳ worker nào bị người dùng bấm Ctrl+C trực tiếp ở cửa sổ con -> dừng mềm toàn bộ
                if any(code == EXIT_CODE_USER_STOP for code in exit_codes.values()):
                    user_stopped = True
                    print("\n[!] Phát hiện người dùng bấm Ctrl+C ở cửa sổ Worker -> Dừng toàn bộ hệ thống...")
                    try:
                        with open(stop_signal_file, "w", encoding="utf-8"):
                            pass
                    except Exception:
                        pass
                    wait_deadline = time.time() + 12.0
                    while time.time() < wait_deadline:
                        if all(p.poll() is not None for _, p in processes):
                            break
                        time.sleep(0.5)
                    for idx, p in processes:
                        if p.poll() is None:
                            try:
                                p.terminate()
                                p.wait(timeout=2)
                            except Exception:
                                pass
                        exit_codes[idx] = p.poll()
                    break

                if all_done:
                    break
                time.sleep(15)
        except KeyboardInterrupt:
            user_stopped = True
            print("\n[!] Người dùng nhấn Ctrl+C! Đang gửi tín hiệu DỪNG MỀM để lưu hết dữ liệu & cờ...")
            try:
                with open(stop_signal_file, "w", encoding="utf-8"):
                    pass
            except Exception:
                pass

            wait_deadline = time.time() + 12.0
            while time.time() < wait_deadline:
                if all(p.poll() is not None for _, p in processes):
                    break
                time.sleep(0.5)

            for idx, p in processes:
                if p.poll() is None:
                    try:
                        p.terminate()
                        p.wait(timeout=2)
                    except Exception:
                        pass
                exit_codes[idx] = p.poll()
            time.sleep(0.5)

        if os.path.exists(stop_signal_file):
            try:
                os.remove(stop_signal_file)
            except Exception:
                pass

        if step_mode == 1:
            total_links, found_files = check_links_exist_for_step2(target_type, num_workers)
            print("\n" + "=" * 60)
            print(f"📊 TỔNG KẾT CHU KỲ #{cycle_num} - BƯỚC 1 (CÀO LINKS {label}):")
            for lf, cnt in found_files:
                print(f"   - {lf}: {cnt} links đã lưu")
            print(f"   - Tổng cộng links hiện có: {total_links}")
            print("=" * 60)
        else:
            # Bước 2: Gộp ngay dữ liệu vừa cào được sau mỗi chu kỳ (giải phóng file tạm & đồng bộ data tổng)
            merge_scraper_results(cycle_worker_files, main_file, extract_key, label)

        # Tự động dọn sạch Cache của toàn bộ worker sau mỗi chu kỳ
        clean_all_worker_caches()

        if user_stopped:
            print("\n[!] Đã dừng hoàn toàn theo yêu cầu của người dùng (Ctrl+C). Không tự chạy lại.")
            break

        # Kiểm tra từng worker để quyết định chạy tiếp hay đã xong
        next_indices = []
        for idx, _ in processes:
            code = exit_codes.get(idx, 1)
            if code == EXIT_CODE_COMPLETED:
                print(f"  [✔] Worker {idx + 1} đã hoàn tất 100% danh sách được giao.")
            elif code == EXIT_CODE_CYCLE_RESET:
                crash_streaks[idx] = 0
                next_indices.append(idx)
            elif code == EXIT_CODE_USER_STOP:
                user_stopped = True
            else:
                # Worker bị crash giữa chừng (vd Exit:1)
                new_pos = get_worker_flag_progress(target_type, idx, step_mode)
                if new_pos > cycle_prev_progress[idx]:
                    crash_streaks[idx] = 0
                    print(f"  [!] Worker {idx + 1} thoát bất thường (Exit:{code}) nhưng có tiến triển -> Tự động chạy tiếp!")
                    next_indices.append(idx)
                else:
                    crash_streaks[idx] += 1
                    if crash_streaks[idx] < MAX_CONSECUTIVE_CRASHES:
                        print(f"  [!] Worker {idx + 1} thoát bất thường (Exit:{code}, lần {crash_streaks[idx]}/{MAX_CONSECUTIVE_CRASHES}) -> Thử chạy lại...")
                        next_indices.append(idx)
                    else:
                        print(f"  [✖] Worker {idx + 1} bị lỗi liên tiếp {MAX_CONSECUTIVE_CRASHES} lần không tiến triển -> Tạm dừng worker này để tránh lặp vô hạn!")

        if user_stopped or not next_indices:
            if not user_stopped and not next_indices:
                print("\n" + "=" * 60)
                print(f"🎉 TẤT CẢ WORKER ĐÃ HOÀN THÀNH 100% QUY TRÌNH {step_label}!")
                print("=" * 60)
            break

        active_indices = next_indices
        cycle_num += 1
        print(f"\n[*] 🔄 Hệ thống vừa xả RAM & dọn Cache xong. Tự động chạy tiếp Chu kỳ #{cycle_num} sau 3 giây...")
        time.sleep(3)

    # Dọn dẹp các file map_queries tạm khi Bước 1 / Cơ chế 3 đã hoàn tất 100% (không giữ rác nếu đã xong hết)
    if step_mode in (1, 3) and not user_stopped and not active_indices:
        for cfg in all_worker_configs:
            qf = cfg["queries_file"]
            try:
                if qf and os.path.exists(qf):
                    os.remove(qf)
            except Exception:
                pass


def merge_scraper_results(worker_files, main_file, extract_key, label="ĐỊA ĐIỂM"):
    if not acquire_file_lock(main_file):
        return
    try:
        _do_merge_scraper_results(worker_files, main_file, extract_key, label)
    finally:
        release_file_lock(main_file)


def _do_merge_scraper_results(worker_files, main_file, extract_key, label):
    main_records = []
    if os.path.exists(main_file):
        try:
            with open(main_file, "r", encoding="utf-8") as f:
                main_records = json.load(f)
        except Exception as e:
            print(f"[!] Lỗi đọc tệp '{main_file}': {e}. Sẽ ghi mới hoàn toàn.")

    existing_keys = set()
    for r in main_records:
        k = extract_key(r.get("url", ""))
        if k:
            existing_keys.add(k)

    added_total = 0
    skipped_duplicates = 0
    per_worker_added = {}

    for output_file, queries_file in worker_files:
        if not os.path.exists(output_file):
            continue
        try:
            with open(output_file, "r", encoding="utf-8") as f:
                worker_data = json.load(f)
        except Exception:
            continue

        added_here = 0
        for item in worker_data:
            k = extract_key(item.get("url", ""))
            if k and k in existing_keys:
                skipped_duplicates += 1
                continue

            # Đồng bộ schema
            for field in ("cuisineType", "email", "facebook", "instagram", "source"):
                item.setdefault(field, "")

            main_records.append(item)
            if k:
                existing_keys.add(k)
            added_here += 1
            added_total += 1

        per_worker_added[output_file] = added_here

    # Đánh lại số STT liên tục
    for idx, item in enumerate(main_records):
        item["stt"] = idx + 1

    # Lưu file chính (atomic write)
    tmp = main_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(main_records, f, ensure_ascii=False, indent=2)
    os.replace(tmp, main_file)

    print("\n" + "=" * 60)
    print(f"✅ GỘP DỮ LIỆU {label} THÀNH CÔNG VÀO '{main_file}'!")
    for wf, cnt in per_worker_added.items():
        print(f"   - {wf}: thêm {cnt} địa điểm mới")
    print(f"   - Bỏ qua trùng lặp (chống trùng chéo): {skipped_duplicates}")
    print(f"   - Tổng số địa điểm hiện tại trong {main_file}: {len(main_records)}")
    print("=" * 60)

    # Dọn dẹp tệp tạm
    for output_file, queries_file in worker_files:
        try:
            if os.path.exists(output_file):
                shutil.move(output_file, output_file + ".merged")
            if os.path.exists(queries_file):
                os.remove(queries_file)
            done_file = output_file + ".done"
            if os.path.exists(done_file):
                os.remove(done_file)
        except Exception:
            pass


# ==================== PHẦN 2: QUẢN LÝ CÀO EMAIL (HARVEST) ====================
def run_harvest(target_type, num_workers, show_browser, custom_output=None):
    if target_type == "restaurant":
        main_file = custom_output or DEFAULT_RESTAURANT_FILE
        script_name = DEFAULT_RESTAURANT_SCRIPT
        label = "NHÀ HÀNG"
    else:
        main_file = custom_output or DEFAULT_HOTEL_FILE
        script_name = DEFAULT_HOTEL_SCRIPT
        label = "KHÁCH SẠN"

    print("=" * 60)
    print(f"  BẮT ĐẦU QUY TRÌNH CÀO EMAIL CHO {label}")
    print(f"  Tệp dữ liệu nguồn: '{main_file}'")
    print("=" * 60)

    scraper_mod = load_maps_scraper_module(script_name)
    extract_key = get_extract_key_func(scraper_mod)

    if not os.path.exists(main_file):
        print(f"[!] Không tìm thấy tệp {main_file}. Cần quét địa điểm trước.")
        return

    with open(main_file, "r", encoding="utf-8") as f:
        records = json.load(f)

    # Lọc ra các dòng thiếu email
    missing = [r for r in records if not r.get("email") or r["email"].strip() == ""]
    print(f"[*] Tổng số địa điểm: {len(records)}")
    print(f"[*] Số địa điểm thiếu email cần quét: {len(missing)}")

    if not missing:
        print("[*] Tất cả các địa điểm đã có email. Kết thúc!")
        return

    # Chia dữ liệu cho các worker
    partitions = split_list(missing, num_workers)
    processes = []
    worker_files = []

    print(f"[*] Đang khởi chạy {num_workers} luồng trình duyệt song song cào email...")
    for idx, part in enumerate(partitions):
        # Đảo ngược thứ tự quét cho các worker lẻ
        if idx % 2 == 1:
            part = part[::-1]

        filename = f"data_worker_{target_type}_{idx + 1}.json"
        log_name = f"harvester_worker_{target_type}_{idx + 1}.log"

        with open(filename, "w", encoding="utf-8") as f:
            json.dump(part, f, ensure_ascii=False, indent=2)

        # Xóa file .done cũ của worker này nếu có
        done_marker = filename + ".done"
        if os.path.exists(done_marker):
            try:
                os.remove(done_marker)
            except Exception:
                pass

        worker_files.append(filename)

        # Command chạy harvester
        cmd = [sys.executable, EMAIL_HARVESTER_SCRIPT, filename, log_name]
        if show_browser:
            cmd.append("--show-browser")

        p = subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == 'win32' else 0)
        processes.append(p)
        print(f"    - Worker {idx + 1} chạy với tệp: {filename} -> log: {log_name}")
        time.sleep(2)

    print("\n[*] Đang giám sát các worker cào email... (Nhấn Ctrl+C để dừng và gộp kết quả hiện tại)")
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
            time.sleep(10)
    except KeyboardInterrupt:
        print("\n[!] Dừng cào sớm theo yêu cầu. Đang đóng các Worker...")
        for p in processes:
            try:
                p.terminate()
            except Exception:
                pass

    # Gộp kết quả cào email
    merge_harvest_results(worker_files, main_file, extract_key, label)


def merge_harvest_results(worker_files, main_file, extract_key, label="ĐỊA ĐIỂM"):
    if not acquire_file_lock(main_file):
        return
    try:
        _do_merge_harvest_results(worker_files, main_file, extract_key, label)
    finally:
        release_file_lock(main_file)


def _do_merge_harvest_results(worker_files, main_file, extract_key, label):
    if not os.path.exists(main_file):
        return

    with open(main_file, "r", encoding="utf-8") as f:
        source_records = json.load(f)

    # Lập chỉ mục theo URL
    by_key = {}
    for r in source_records:
        k = extract_key(r.get("url", ""))
        if k:
            by_key[k] = r

    new_emails_count = 0
    skipped_no_key = 0
    fields_to_merge = ("email", "phone", "website", "address", "facebook", "instagram", "cuisineType", "source")
    per_worker_added = {}

    for wf in worker_files:
        if not os.path.exists(wf):
            continue
        try:
            with open(wf, "r", encoding="utf-8") as f:
                worker_data = json.load(f)
        except Exception:
            continue

        added_here = 0
        for item in worker_data:
            k = extract_key(item.get("url", ""))
            target = by_key.get(k) if k else None
            if not target:
                skipped_no_key += 1
                continue

            for field in fields_to_merge:
                w_val = (item.get(field) or "").strip()
                o_val = (target.get(field) or "").strip()
                if w_val and not o_val:
                    target[field] = w_val
                    if field == "email":
                        new_emails_count += 1
                        added_here += 1

        per_worker_added[wf] = added_here

    # Đánh lại STT liên tục
    for idx, item in enumerate(source_records):
        item["stt"] = idx + 1

    # Lưu atomic
    tmp = main_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(source_records, f, ensure_ascii=False, indent=2)
    os.replace(tmp, main_file)

    print("\n" + "=" * 60)
    print(f"✅ GỘP EMAIL MỚI CHO {label} THÀNH CÔNG VÀO '{main_file}'!")
    for wf, cnt in per_worker_added.items():
        print(f"   - {wf}: bổ sung {cnt} email mới")
    print(f"   - Tổng cộng thêm mới vào tệp chính {main_file}: {new_emails_count}")
    if skipped_no_key:
        print(f"   - ⚠️  Bỏ qua {skipped_no_key} bản ghi không khớp được khóa URL ổn định.")
    print("=" * 60)

    # Dọn dẹp tệp tạm
    for wf in worker_files:
        try:
            if os.path.exists(wf):
                shutil.move(wf, wf + ".merged")
            done_file = wf + ".done"
            if os.path.exists(done_file):
                os.remove(done_file)
        except Exception:
            pass


# ==================== MAIN ORCHESTRATOR ====================
def main():
    parser = argparse.ArgumentParser(description="Bộ điều phối đa luồng Google Maps Scraper & Email Harvester (Hỗ trợ Khách sạn & Nhà hàng)")
    parser.add_argument("--scrape", action="store_true", help="Chạy quét địa điểm mới từ Google Maps")
    parser.add_argument("--harvest", action="store_true", help="Chạy cào bổ sung email")
    parser.add_argument("--type", choices=["hotel", "restaurant"], default=None, help="Chọn loại: 'hotel' (Khách sạn) hoặc 'restaurant' (Nhà hàng)")
    parser.add_argument("--hotel", action="store_true", help="Chỉ định cào Khách sạn")
    parser.add_argument("--restaurant", action="store_true", help="Chỉ định cào Nhà hàng")
    parser.add_argument("--workers", type=int, default=2, help="Số lượng tiến trình chạy song song (Mặc định: 2)")
    parser.add_argument("--show", action="store_true", help="Hiển thị trình duyệt Chrome khi cào (Mặc định: chạy ngầm headless)")
    parser.add_argument("--no-auth", action="store_true", help="Chạy trình duyệt trắng, bỏ qua tài khoản Google đã kích hoạt")
    parser.add_argument("--max-results", type=int, default=500000, help="Số lượng địa điểm tối đa mỗi worker cần thu thập (Mặc định: 500000)")
    parser.add_argument("--output", type=str, default=None, help="Tùy chỉnh file dữ liệu chính (mặc định: data.json cho hotel, data_restaurants.json cho restaurant)")
    parser.add_argument("--step", type=int, choices=[1, 2, 3], default=None, help="Chọn bước cào Maps: 1 (Cào Links), 2 (Cào Thông tin chi tiết) hoặc 3 (Luân phiên)")
    parser.add_argument("--start-step", type=int, choices=[1, 2], default=1, help="Khi dùng --step 3, chọn bước bắt đầu: 1 (Cào Links) hoặc 2 (Cào Chi Tiết)")

    args = parser.parse_args()

    # Xác định loại địa điểm (hotel hoặc restaurant)
    target_type = None
    if args.restaurant:
        target_type = "restaurant"
    elif args.hotel:
        target_type = "hotel"
    elif args.type:
        target_type = args.type

    # Kiểm tra số lượng worker
    if args.workers < 1:
        print("[!] Số lượng workers phải lớn hơn hoặc bằng 1. Đặt về mặc định: 2")
        args.workers = 2

    is_scrape = args.scrape
    is_harvest = args.harvest

    # Nếu người dùng không chỉ định --scrape hay --harvest, hỏi tương tác
    if not is_scrape and not is_harvest:
        print("\n" + "=" * 60)
        print("  BỘ ĐIỀU PHỐI SCRAPER & HARVESTER")
        print("  [1] Quét địa điểm mới từ Google Maps (--scrape)")
        print("  [2] Cào bổ sung Email cho dữ liệu đã có (--harvest)")
        print("=" * 60)
        try:
            act_choice = input("Nhập hành động [1 hoặc 2] (mặc định 1): ").strip()
            if act_choice == "2":
                is_harvest = True
            else:
                is_scrape = True
        except (KeyboardInterrupt, EOFError):
            is_scrape = True

    action_label = "cào Maps" if is_scrape else "cào Email"

    # Nếu chưa truyền loại hình qua cờ lệnh, hỏi tương tác
    if not target_type:
        target_type = prompt_target_type(action_label)

    # Thực thi hành động
    if is_scrape:
        run_scrape(target_type, args.workers, args.show, args.max_results, args.output, use_auth=not args.no_auth, step_mode=args.step, start_step=args.start_step)
    else:
        run_harvest(target_type, args.workers, args.show, args.output)


if __name__ == "__main__":
    main()
