#!/usr/bin/env python3
"""일본 최저가 출발 전광판 — 정적 데이터 빌더.

기존 미니앱(app.py)의 데이터 수집·오키나와 제외·수하물 포함가 추정 로직을 그대로 재사용하되
Flask/SQLite 의존을 제거하고, GitHub Pages 에서 바로 `fetch` 할 수 있는 정적 JSON 을 만든다.

출력 (data/):
  - board.json    : 공항 순서(부산→대구→청주→인천)와 노선별 최저가 요약 + TOP3 + 월별 최저가
  - months.json   : { "YYYY-MM": { "PUS": { "<목적지>": <slim> } } } 출발월 필터용
  - weekend.json  : { "PUS": { "<목적지>": <slim> } } 주말 끼임(토·일) 최저가용

로컬 실행:  python3 scripts/build_data.py
"""
import html as htmllib
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")

# Strict Okinawa exclusion (codes & names)
EXCLUDED_CODES = {"OKA", "ISG", "MMY", "SHI", "UEO", "KTD", "MMD", "OGN", "TRA"}
EXCLUDED_NAMES = {"오키나와", "이시가키", "미야코지마", "미야코", "나하", "요나구니"}

# Requested airport display order: 부산 → 대구 → 청주 → 인천
DEP_ORDER = ["PUS", "TAE", "CJJ", "ICN"]
DEP_META = {
    "PUS": {"city": "부산", "airport": "김해국제공항", "en": "BUSAN · GIMHAE"},
    "TAE": {"city": "대구", "airport": "대구국제공항", "en": "DAEGU INT'L"},
    "CJJ": {"city": "청주", "airport": "청주국제공항", "en": "CHEONGJU INT'L"},
    "ICN": {"city": "인천", "airport": "인천국제공항", "en": "INCHEON INT'L"},
}

DEST_EN = {
    "도쿄": "TOKYO", "오사카": "OSAKA", "후쿠오카": "FUKUOKA", "삿포로": "SAPPORO",
    "나고야": "NAGOYA", "나가사키": "NAGASAKI", "구마모토": "KUMAMOTO",
    "가고시마": "KAGOSHIMA", "다카마쓰": "TAKAMATSU", "마쓰야마": "MATSUYAMA",
    "시즈오카": "SHIZUOKA", "히로시마": "HIROSHIMA", "기타큐슈": "KITAKYUSHU",
    "오카야마": "OKAYAMA", "요나고": "YONAGO", "센다이": "SENDAI",
    "미야자키": "MIYAZAKI", "사가": "SAGA", "고베": "KOBE",
    "오비히로": "OBIHIRO", "이바라키": "IBARAKI", "아오모리": "AOMORI",
    "니가타": "NIIGATA", "하코다테": "HAKODATE", "고마쓰": "KOMATSU",
    "오이타": "OITA", "아키타": "AKITA", "도야마": "TOYAMA",
}

DEST_CODE_TO_CITY = {
    "NRT": "도쿄", "HND": "도쿄", "KIX": "오사카", "ITM": "오사카", "UKB": "고베",
    "FUK": "후쿠오카", "CTS": "삿포로", "HKD": "하코다테", "NGO": "나고야",
    "KOJ": "가고시마", "KMJ": "구마모토", "NGS": "나가사키", "KKJ": "기타큐슈",
    "TAK": "다카마쓰", "MYJ": "마쓰야마", "FSZ": "시즈오카", "HIJ": "히로시마",
    "YGJ": "요나고", "OKJ": "오카야마", "SDJ": "센다이", "HSG": "사가",
    "KMI": "미야자키", "OBO": "오비히로", "IBR": "이바라키", "AOJ": "아오모리",
    "KIJ": "니가타", "KMQ": "고마쓰", "OIT": "오이타", "AXT": "아키타", "TOY": "도야마",
}

JP_CODES = set(DEST_CODE_TO_CITY.keys()) | EXCLUDED_CODES

# Round-trip checked baggage (15kg) policy estimate (KRW) when source is NOT an agency package
PKG_SOURCES = {"하나투어", "모두투어", "땡처리 항공권", "뜨자고(땡처리)"}
AIRLINE_BAG_EST = {
    "대한항공": (0, "FSC 23kg 기본 포함"),
    "아시아나항공": (0, "FSC 23kg 기본 포함"),
    "일본항공": (0, "FSC 23kg 기본 포함"),
    "ANA": (0, "FSC 23kg 기본 포함"),
    "진에어": (0, "기본 15kg 포함 (슈퍼로우 제외 주의)"),
    "에어부산": (40000, "특가 위탁 미포함 · 왕복 15kg 추정 +4만"),
    "제주항공": (50000, "특가 위탁 미포함 · 왕복 15kg 추정 +5만"),
    "티웨이항공": (50000, "이벤트 운임 미포함 · 왕복 15kg 추정 +5만"),
    "트리니티항공": (50000, "특가 위탁 미포함 · 왕복 15kg 추정 +5만"),
    "이스타항공": (50000, "특가 위탁 미포함 · 왕복 15kg 추정 +5만"),
    "에어서울": (50000, "특가 위탁 미포함 · 왕복 15kg 추정 +5만"),
    "에어로케이": (50000, "베이직 미포함 · 왕복 15kg 추정 +5만"),
    "피치항공": (70000, "위탁 미포함 · 왕복 20kg 추정 +7만"),
    "항공사 조합": (50000, "LCC 조합 가정 · 왕복 15kg 추정 +5만"),
}

USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 "
    "Chrome/131.0.0.0 Mobile Safari/537.36"
)


def fetch_url(url, timeout=15, retries=3):
    """URL 을 내려받는다. 실패하면 짧게 쉬었다가 다시 시도한다."""
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception as e:  # noqa: BLE001
            last = e
            if i < retries - 1:
                time.sleep(1.5 * (i + 1))
    raise last


def make_naver_link(dep, code, dep_date, ret_date):
    if not (dep and code and dep_date and ret_date):
        return None
    d1 = dep_date.replace("-", "")
    d2 = ret_date.replace("-", "")
    return (
        f"https://flight.naver.com/flights/international/"
        f"{dep}:airport-{code}:airport-{d1}/{code}:airport-{dep}:airport-{d2}"
        f"?adult=1&isDirect=true&fareType=Y"
    )


def estimate_baggage(airline, source):
    if source in PKG_SOURCES:
        return 0, "confirmed_pkg", "여행사 공동구매 · 통상 15kg 포함 (예약 전 확인)"
    add, note = AIRLINE_BAG_EST.get(airline, (50000, "위탁 15kg 추정 +5만 (예약 전 확인)"))
    status = "included_est" if add == 0 else "added_est"
    return add, status, note


def fetch_airmoa():
    raw = fetch_url("https://www.airmoa.kr/data/ai/index.json", timeout=15)
    idx = json.loads(raw)
    updated_at = idx.get("updated_at", "")
    jp_files = [f for f in idx.get("files", []) if f.get("region") == "일본"]

    rows = []
    errors = []

    def _get_month(f):
        return json.loads(fetch_url(f["url"], timeout=15))

    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(_get_month, f): f for f in jp_files}
        for fut in as_completed(futs):
            try:
                data = fut.result()
                cols = data.get("columns", [])
                for r in data.get("rows", []):
                    d = dict(zip(cols, r))
                    dep = d.get("departure_airport")
                    if dep not in DEP_ORDER:
                        continue
                    code = (d.get("code") or "").upper()
                    dest = d.get("destination") or DEST_CODE_TO_CITY.get(code, "")
                    if code in EXCLUDED_CODES or dest in EXCLUDED_NAMES or "오키나와" in dest:
                        continue
                    price = d.get("price")
                    if not isinstance(price, (int, float)) or price <= 0:
                        continue
                    airline = d.get("airline") or "항공사"
                    source = d.get("source") or "네이버 항공권"
                    bag_add, bag_status, bag_note = estimate_baggage(airline, source)
                    link = d.get("link") or make_naver_link(dep, code, d.get("dep_date"), d.get("ret_date"))
                    rows.append({
                        "dep": dep,
                        "dest": dest,
                        "dest_en": DEST_EN.get(dest, code or "JAPAN"),
                        "code": code,
                        "dep_date": d.get("dep_date") or "",
                        "dep_dow": d.get("dep_dow") or "",
                        "ret_date": d.get("ret_date") or "",
                        "ret_dow": d.get("ret_dow") or "",
                        "nights": d.get("nights"),
                        "airline": airline,
                        "base_price": int(price),
                        "bag_add": bag_add,
                        "bag_price": int(price) + bag_add,
                        "bag_status": bag_status,
                        "bag_note": bag_note,
                        "avg_30d": int(d["avg_30d"]) if d.get("avg_30d") else None,
                        "discount_pct": d.get("discount_pct"),
                        "leave_days": d.get("leave_days"),
                        "weekend": bool(d.get("weekend")),
                        "holiday": bool(d.get("holiday")),
                        "source": source,
                        "is_pkg": source in PKG_SOURCES,
                        "link": link,
                    })
            except Exception as e:  # noqa: BLE001
                f = futs[fut]
                errors.append(f"airmoa:{f.get('url', '?')}:{e}")
    return rows, updated_at, errors


def fetch_tteujago():
    rows = []
    now = datetime.now(KST)
    try:
        html = fetch_url("https://tteujago.co.kr/ttang.php", timeout=15)
        matches = re.findall(
            r'<a[^>]+href=[\'"](https://tteujago\.co\.kr/ttang\.php\?route=([A-Z]{3})-([A-Z]{3}))[\'"][^>]*>(.*?)</a>',
            html,
            re.S,
        )
        for url, orig, dest, inner in matches:
            if orig not in DEP_ORDER or dest not in JP_CODES or dest in EXCLUDED_CODES:
                continue
            txt = " ".join(re.sub(r"<[^>]+>", " ", htmllib.unescape(inner)).split())
            m_price = re.search(r"([0-9,]+)\s*원~?", txt)
            if not m_price:
                continue
            price = int(m_price.group(1).replace(",", ""))
            m_date = re.search(r"(\d{1,2})/(\d{1,2})\s*출발부터", txt)
            dep_date = ""
            if m_date:
                mo, dy = int(m_date.group(1)), int(m_date.group(2))
                # 12월은 올해, 1월~11월은 내년 (2026-12 기준 기존 미니앱과 동일한 규칙)
                yr = now.year if mo >= now.month else now.year + 1
                dep_date = f"{yr:04d}-{mo:02d}-{dy:02d}"
            m_disc = re.search(r"최대\s*(\d+)%", txt)
            disc = int(m_disc.group(1)) if m_disc else None
            city = DEST_CODE_TO_CITY.get(dest, dest)
            rows.append({
                "dep": orig,
                "dest": city,
                "dest_en": DEST_EN.get(city, dest),
                "code": dest,
                "dep_date": dep_date,
                "dep_dow": "",
                "ret_date": "",
                "ret_dow": "",
                "nights": None,
                "airline": "여행사 땡처리",
                "base_price": price,
                "bag_add": 0,
                "bag_price": price,
                "bag_status": "confirmed_pkg",
                "bag_note": "하나·모두투어 단체석 · 통상 15kg 포함 (예약 전 확인)",
                "avg_30d": None,
                "discount_pct": disc,
                "leave_days": None,
                "weekend": False,
                "holiday": False,
                "source": "뜨자고(땡처리)",
                "is_pkg": True,
                "link": url,
            })
    except Exception:  # noqa: BLE001
        pass
    return rows


def _slim(x):
    """응답을 가볍게 유지하기 위한 축약 키 직렬화."""
    o = {
        "c": x["code"],
        "dd": x["dep_date"],
        "dw": x["dep_dow"],
        "rd": x["ret_date"],
        "rw": x["ret_dow"],
        "nt": x["nights"],
        "al": x["airline"],
        "bp": x["base_price"],
        "ba": x["bag_add"],
        "tp": x["bag_price"],
        "bs": x["bag_status"],
        "sc": x["source"],
        "pk": 1 if x["is_pkg"] else 0,
    }
    if x.get("avg_30d"):
        o["av"] = x["avg_30d"]
    if x.get("discount_pct"):
        o["dc"] = x["discount_pct"]
    if x.get("leave_days") is not None:
        o["lv"] = x["leave_days"]
    if x.get("weekend"):
        o["wk"] = 1
    if x.get("holiday"):
        o["hl"] = 1
    lk = x.get("link") or ""
    # 네이버 항공권 링크는 프론트에서 날짜로 조립하므로 저장하지 않는다(용량 절약)
    if lk and not lk.startswith("https://flight.naver.com/"):
        o["lk"] = lk
    return o


def build_payloads(all_rows, airmoa_updated, extra_meta=None):
    months_set = set()
    by_month_full = {}
    weekend_index = {}
    for r in all_rows:
        mo = r["dep_date"][:7] if len(r["dep_date"]) >= 7 else ""
        if mo:
            months_set.add(mo)
            k = (mo, r["dep"], r["dest"])
            cur = by_month_full.get(k)
            if cur is None or r["bag_price"] < cur["tp"]:
                by_month_full[k] = _slim(r)
        if r.get("weekend"):
            dep_map = weekend_index.setdefault(r["dep"], {})
            cur_w = dep_map.get(r["dest"])
            if cur_w is None or r["bag_price"] < cur_w["tp"]:
                dep_map[r["dest"]] = _slim(r)
    months = sorted(months_set)

    month_index = {}
    for (mo, dep, dest), slim_item in by_month_full.items():
        month_index.setdefault(mo, {}).setdefault(dep, {})[dest] = slim_item

    airports_out = []
    for dep in DEP_ORDER:
        sub = [r for r in all_rows if r["dep"] == dep]
        by_dest = {}
        for r in sub:
            by_dest.setdefault(r["dest"], []).append(r)

        routes = []
        for dest, items in by_dest.items():
            best_bag = min(items, key=lambda x: x["bag_price"])
            best_base = min(items, key=lambda x: x["base_price"])
            pkg_items = [x for x in items if x["is_pkg"]]
            best_pkg = min(pkg_items, key=lambda x: x["bag_price"]) if pkg_items else None

            # 월별 최저가 [[mo, 수하물포함가, 기본가], ...]
            mo_pairs = []
            for mo in months:
                m_it = by_month_full.get((mo, dep, dest))
                if m_it:
                    mo_pairs.append([mo, m_it["tp"], m_it["bp"]])

            # 수하물 포함가 기준 TOP 3 (같은 날짜·항공사 중복 제거)
            seen_k = set()
            top3 = []
            for x in sorted(items, key=lambda y: y["bag_price"]):
                k = (x["dep_date"], x["ret_date"], x["airline"])
                if k in seen_k:
                    continue
                seen_k.add(k)
                top3.append(_slim(x))
                if len(top3) >= 3:
                    break

            rt_obj = {
                "dest": dest,
                "dest_en": best_bag["dest_en"],
                "code": best_bag["code"],
                "cnt": len(items),
                "bb": _slim(best_bag),
                "mo": mo_pairs,
                "t3": top3,
            }
            if (best_base["dep_date"], best_base["base_price"]) != (best_bag["dep_date"], best_bag["base_price"]):
                rt_obj["bx"] = _slim(best_base)
            if best_pkg:
                rt_obj["bp"] = _slim(best_pkg)
            routes.append(rt_obj)

        routes.sort(key=lambda rt: rt["bb"]["tp"])
        meta = DEP_META[dep]
        airports_out.append({
            "code": dep,
            "city": meta["city"],
            "airport": meta["airport"],
            "en": meta["en"],
            "routes": routes,
        })

    src_time = (
        airmoa_updated.replace("T", " ")[:16]
        if airmoa_updated
        else datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    )
    weekend_route_count = sum(len(v) for v in weekend_index.values())

    payload = {
        "updated_at": src_time,
        "fetched_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        "months": months,
        "total_flights": len(all_rows),
        "pkg_flights": len([r for r in all_rows if r["is_pkg"]]),
        "route_count": sum(len(ap["routes"]) for ap in airports_out),
        "weekend_route_count": weekend_route_count,
        "airports": airports_out,
    }
    if extra_meta:
        payload.update(extra_meta)
    return payload, month_index, weekend_index


def write_json(name, obj):
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
    return path, os.path.getsize(path)


def main():
    errors = []
    airmoa_rows, airmoa_updated = [], ""
    ttang_rows = []

    with ThreadPoolExecutor(max_workers=2) as ex:
        f_a = ex.submit(fetch_airmoa)
        f_t = ex.submit(fetch_tteujago)
        try:
            airmoa_rows, airmoa_updated, am_errors = f_a.result()
            errors.extend(am_errors)
        except Exception as e:  # noqa: BLE001
            errors.append(f"airmoa:{e}")
        try:
            ttang_rows = f_t.result()
        except Exception as e:  # noqa: BLE001
            errors.append(f"tteujago:{e}")

    all_rows = airmoa_rows + ttang_rows

    if not all_rows:
        print("[build_data] 수집 결과가 0건입니다. 기존 data/*.json 을 유지합니다.", file=sys.stderr)
        for e in errors[:5]:
            print("  -", e, file=sys.stderr)
        return 1

    payload, month_index, weekend_index = build_payloads(
        all_rows, airmoa_updated, extra_meta={"collect_errors": errors[:5]}
    )

    p_board, s_board = write_json("board.json", payload)
    p_months, s_months = write_json("months.json", month_index)
    p_week, s_week = write_json("weekend.json", weekend_index)

    print("[build_data] 완료")
    print(f"  수집 시각(원본): {payload['updated_at']}  /  빌드: {payload['fetched_at']} KST")
    print(f"  총 {payload['total_flights']:,}건 · 노선 {payload['route_count']}개 · 땡처리 {payload['pkg_flights']:,}건 · 주말 노선 {payload['weekend_route_count']}개")
    print(f"  months: {len(payload['months'])}개월 ({payload['months'][0]} ~ {payload['months'][-1]})")
    for ap in payload["airports"]:
        mn = ap["routes"][0]["bb"]["tp"] if ap["routes"] else None
        print(f"  {ap['code']} {ap['city']}: {len(ap['routes'])}개 노선 · 수하물 포함 최저 {mn:,}원" if mn else f"  {ap['code']}: 노선 없음")
    print(f"  파일: board.json {s_board:,}B · months.json {s_months:,}B · weekend.json {s_week:,}B")
    if errors:
        print(f"  경고 {len(errors)}건(부분 실패): {errors[:3]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
