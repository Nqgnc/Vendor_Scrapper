#!/bin/bash
cd "$(dirname "$0")" || exit 1

if [ -f ".venv/bin/activate" ]; then
    # shellcheck disable=SC1091
    source ".venv/bin/activate"
    PY_CMD="python"
else
    PY_CMD="python3"
fi

pause_prompt() {
    echo ""
    read -r -p "Nhan [Enter] de quay lai Menu..."
}

run_with_caffeinate() {
    if command -v caffeinate >/dev/null 2>&1; then
        caffeinate -i "$@"
    else
        "$@"
    fi
}

while true; do
    clear
    echo "====================================================================="
    echo "   HE THONG CAO DU LIEU GOOGLE MAPS & THU HOACH CONTACT (macOS)"
    echo "====================================================================="
    echo "   Python: $($PY_CMD --version 2>&1) | De xuat mac dinh: 2 Workers"
    echo "---------------------------------------------------------------------"
    echo ""
    echo "   [1] Quet GOOGLE MAPS Khach san (Hotel)      --> data.json"
    echo "   [2] Cao EMAIL & MXH cho Khach san           --> Cap nhat data.json"
    echo ""
    echo "   [3] Quet GOOGLE MAPS Nha hang (Restaurant)  --> data_restaurants.json"
    echo "       (Tu dong tiep tuc tu checkpoint & flag hien co)"
    echo "   [4] Cao EMAIL & MXH cho Nha hang            --> Cap nhat data_restaurants.json"
    echo ""
    echo "   [5] Lam sach, loc trung & xoa rac ngoai tinh (clean_data.py)"
    echo "   [6] Xuat du lieu ra file Excel (.xlsx) de xem va su dung"
    echo "   [7] Xem thong ke tong quan tien do & du lieu"
    echo "   [8] Mo thu muc chua du lieu trong Finder"
    echo "   [9] Dang nhap / Kich hoat tai khoan Google (Tang hieu qua cao Maps)"
    echo ""
    echo "   [0] Thoat"
    echo "====================================================================="
    read -r -p "Nhap lua chon cua ban [0-9]: " choice

    case "$choice" in
        1)
            clear
            echo "====================================================================="
            echo " DANG CHAY CAO GOOGLE MAPS KHACH SAN (2 WORKERS SONG SONG)..."
            echo " (Nhan Ctrl+C bat ky luc nao de dung va luu du lieu tu dong)"
            echo "====================================================================="
            run_with_caffeinate "$PY_CMD" run.py --scrape --hotel --workers 2
            pause_prompt
            ;;
        2)
            clear
            echo "====================================================================="
            echo " DANG CAO EMAIL CHO KHACH SAN TRONG data.json (2 WORKERS)..."
            echo "====================================================================="
            run_with_caffeinate "$PY_CMD" run.py --harvest --hotel --workers 2
            pause_prompt
            ;;
        3)
            clear
            echo "====================================================================="
            echo " DANG TIEP TUC CAO GOOGLE MAPS NHA HANG (2 WORKERS SONG SONG)..."
            echo " He thong se tu nhan dien Checkpoint & Flag de chay tiep!"
            echo "====================================================================="
            run_with_caffeinate "$PY_CMD" run.py --scrape --restaurant --workers 2
            pause_prompt
            ;;
        4)
            clear
            echo "====================================================================="
            echo " DANG CAO EMAIL CHO NHA HANG TRONG data_restaurants.json..."
            echo "====================================================================="
            run_with_caffeinate "$PY_CMD" run.py --harvest --restaurant --workers 2
            pause_prompt
            ;;
        5)
            clear
            echo "====================================================================="
            echo " DANG LAM SACH VA LOC DU LIEU (clean_data.py)..."
            echo "====================================================================="
            "$PY_CMD" clean_data.py
            pause_prompt
            ;;
        6)
            clear
            echo "====================================================================="
            echo " DANG XUAT DU LIEU SANG EXCEL (.xlsx)..."
            echo "====================================================================="
            "$PY_CMD" export_excel.py all
            pause_prompt
            ;;
        7)
            clear
            "$PY_CMD" thong_ke.py
            pause_prompt
            ;;
        8)
            open .
            ;;
        9)
            clear
            echo "====================================================================="
            echo " DANG NHAP & KICH HOAT TAI KHOAN GOOGLE CHO SCRAPER"
            echo "====================================================================="
            "$PY_CMD" login_account.py
            pause_prompt
            ;;
        0)
            exit 0
            ;;
        *)
            ;;
    esac
done
