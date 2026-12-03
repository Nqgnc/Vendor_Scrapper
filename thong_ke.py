import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

def check_file_stats(filename, label):
    path = os.path.join(SCRIPT_DIR, filename)
    print(f"\n--- {label.upper()} ({filename}) ---")
    if not os.path.exists(path):
        print("  [!] Tep chua ton tai.")
        return
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        total = len(data)
        has_phone = sum(1 for x in data if (x.get("phone") or "").strip())
        has_web = sum(1 for x in data if (x.get("website") or "").strip())
        has_fb = sum(1 for x in data if (x.get("facebook") or "").strip())
        has_ig = sum(1 for x in data if (x.get("instagram") or "").strip())
        has_email = sum(1 for x in data if (x.get("email") or "").strip())
        
        print(f"  * Tong so dia diem: {total:,}")
        print(f"  * Co so dien thoai: {has_phone:,} ({has_phone/total*100:.1f}%)" if total else "  * Co SDT: 0")
        print(f"  * Co Website:       {has_web:,} ({has_web/total*100:.1f}%)" if total else "  * Co Website: 0")
        print(f"  * Co Facebook:      {has_fb:,} ({has_fb/total*100:.1f}%)" if total else "  * Co Facebook: 0")
        print(f"  * Co Instagram:     {has_ig:,} ({has_ig/total*100:.1f}%)" if total else "  * Co Instagram: 0")
        print(f"  * Da co Email:      {has_email:,} ({has_email/total*100:.1f}%)" if total else "  * Da co Email: 0")
        print(f"  * Can cao them Email: {total - has_email:,}" if total else "")
    except Exception as e:
        print(f"  [!] Loi doc file: {e}")

def check_workers_stats():
    print("\n--- TIEN DO CRAWL HIEN TAI TRONG LINKS_WORKERS & FLAG_WORKER ---")
    links_dir = os.path.join(SCRIPT_DIR, "links_workers")
    flag_dir = os.path.join(SCRIPT_DIR, "Flag_Worker")
    
    if os.path.exists(links_dir):
        files = [f for f in os.listdir(links_dir) if f.endswith(".json")]
        for f in sorted(files):
            try:
                with open(os.path.join(links_dir, f), 'r', encoding='utf-8') as fl:
                    links = json.load(fl)
                print(f"  * {f}: {len(links):,} links da thu thap")
            except Exception:
                pass

    if os.path.exists(flag_dir):
        flags = [f for f in os.listdir(flag_dir) if f.endswith(".json")]
        for f in sorted(flags):
            try:
                with open(os.path.join(flag_dir, f), 'r', encoding='utf-8') as ff:
                    fg = json.load(ff)
                w_id = fg.get("worker_id")
                step = fg.get("current_step")
                s1 = fg.get("step_1", {})
                last_q = s1.get("last_query_index", 0)
                tot_q = s1.get("total_queries", 0)
                print(f"  * {f} (Worker {w_id}): Buoc={step} | Query={last_q}/{tot_q} | Cap nhat: {fg.get('updated_at')}")
            except Exception:
                pass

def main():
    print("=" * 60)
    print("       THONG KE DU LIEU HE THONG HOTEL / RESTAURANT SCRAPER")
    print("=" * 60)
    check_file_stats("data.json", "Khach San (Hotels)")
    check_file_stats("data_restaurants.json", "Nha Hang (Restaurants)")
    check_workers_stats()
    print("=" * 60)

if __name__ == "__main__":
    main()
