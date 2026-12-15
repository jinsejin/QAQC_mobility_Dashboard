# BMW i3 에너지 소비 대시보드 (최종) — Streamlit
# 페이지(상단 메뉴): 1 전체 분석(실제 데이터)  2 에너지 소비 예측(①②)  3 이탈 모니터링(③). 계절은 오른쪽 위에서 모든 페이지 공통
# 데이터: data/대시보드용/ CSV 10개만 읽음 (재학습·수정 없음). 모델 = 안전 방식("안전빵 모델"), SoC 1%p = 228 Wh
# 실행: .venv\Scripts\streamlit.exe run dashboard_final\app.py --server.port 8614 --theme.base light
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

# ---------------- 설정 ----------------
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "대시보드용"
FILES = {
    "조건": "1_조건표.csv", "거리": "2_거리별_예측표.csv", "설정": "3_설정값.csv", "성능": "4_모델성능_비교.csv",
    "위험": "5_멈출위험_시뮬레이션.csv", "조건평균": "6_실제평균_조건별.csv", "조합평균": "7_실제평균_전체조합.csv",
    "출발평균": "8_실제평균_냉난방x출발.csv", "관리도": "9_관리도_트립별.csv", "구간": "10_구간_예측이탈_SoC.csv",
}
TEMPS = {"겨울": ["3 이하", "3 초과~5 이하", "5 초과"], "여름": ["20 이하", "20 초과~25 이하", "25 초과"]}
TEMP_LABEL = {"3 이하": "3°C 이하", "3 초과~5 이하": "3~5°C", "5 초과": "5°C 초과",
              "20 이하": "20°C 이하", "20 초과~25 이하": "20~25°C", "25 초과": "25°C 초과"}
SPEEDS = ["30 미만", "30~60", "60 이상"]
SPEED_LABEL = {"30 미만": "30 km/h 미만", "30~60": "30~60 km/h", "60 이상": "60 km/h 이상"}
SLOPES = ["내리막", "평지", "오르막"]
LEVELS = ["낮음", "보통", "높음"]
LEVEL_FULL = {"겨울": {"낮음": "낮음 (1.0 이하)", "보통": "보통 (1.0~1.7)", "높음": "높음 (1.7 초과)"},
              "여름": {"낮음": "낮음 (0.2 이하)", "보통": "보통 (0.2~0.6)", "높음": "높음 (0.6 초과)"}}
PERF_MODEL = "안전 방식 (초반 5분 상위 90%)"   # 대시보드 계산 방식 (출발 5분 난방 = 상위 90% 값)
PERF_BASE = "계절 평균 (기준선)"
RISK_MODEL = "안전 방식 (상위 90%)"
N_TRIPS = {"겨울": 36, "여름": 27}           # 학습·검증 트립 수
UP, DOWN, BLUE, GREY = "#b5651d", "#4f8a2a", "#4a6fa5", "#9aa3ad"
JUDGE_COLOR = {"정상": BLUE, "주의": "#e0a100", "이상": "#c0392b"}


@st.cache_data
def load():
    return {k: pd.read_csv(DATA / f, encoding="utf-8-sig") for k, f in FILES.items()}


T = load()
CFG = dict(zip(T["설정"]["항목"], T["설정"]["값"]))
WH = float(CFG["배터리 1%p당 에너지(Wh)"])           # 228
MARGIN = float(CFG["안전 여유 배수"])                  # 1.2
GREEN = float(CFG["신호등 초록 기준: 안전 도착 잔량(%) 이상"])   # 20
RED = float(CFG["신호등 빨강 기준: 안전 도착 잔량(%) 미만"])     # 10


def md(text):
    return text.replace("~", "&#126;")   # 마크다운 취소선 방지


def cond_row(season, temp, speed, slope, level):
    c = T["조건"]
    return c[(c["계절"] == season) & (c["외기온 단계"] == temp) & (c["속도대"] == speed) &
             (c["경사 단계"] == slope) & (c["5분 이후 난방"] == level)].iloc[0]


def energy(r, L):
    """1_조건표 계산식 (0_읽어주세요.md). L km를 갈 때 주행·출발5분 난방·이후 난방 에너지(Wh)와 운전 시간(분)"""
    d = r["출발 5분 이동 거리(km)"]
    ds = min(L, d)
    drive = ds * r["주행 소모율 출발 5분(Wh/km)"] + (L - ds) * r["주행 소모율 일반(Wh/km)"]
    h5 = r["출발 5분 난방 전력 상위90%(kW)"] * 1000 * (5 / 60) * (ds / d)
    hl = r["5분 이후 난방 전력(kW)"] * 1000 * (L - ds) / r["속도대 평균 속도(km/h)"]
    minutes = 5 * ds / d + (L - ds) / r["속도대 평균 속도(km/h)"] * 60
    return drive, h5, hl, minutes


def used_pct(r, L):
    return sum(energy(r, L)[:3]) / WH


def max_distance(r, soc, reserve):
    """예측 사용 배터리로 도착 SoC가 reserve 이상 남는 최대 거리 (0.1 km 단위, 최대 400 km)"""
    if soc <= reserve:
        return 0.0
    grid = np.arange(0.1, 400.01, 0.1)
    ok = [L for L in grid if soc - used_pct(r, L) >= reserve]
    return float(ok[-1]) if ok else 0.0


def signal(v):
    if v >= GREEN:
        return "갈 수 있음", "#2e7d32", "#e8f4ea"
    if v >= RED:
        return "주의", "#b07d00", "#fdf4dc"
    return "충전 먼저", "#c0392b", "#fbe9e7"


def kpi(col, lab, big, unit="", sub="", color="#1f2430"):
    col.markdown(f"<div class='kpi'><div class='lab'>{lab}</div>"
                 f"<div class='big' style='color:{color}'>{big}<span class='unit'>{unit}</span></div>"
                 f"<div class='sub'>{md(sub)}</div></div>", unsafe_allow_html=True)


def box_title(box, title, right=""):
    box.markdown(f"<div class='bt'><span>{title}</span><span class='btr'>{md(right)}</span></div>", unsafe_allow_html=True)


def bar_rows(items, vmax, avg=None, vmin=0.0):
    """HTML 가로 막대: items = [(이름, 값, 색, 오른쪽 글자)]. avg가 있으면 세로 기준선"""
    h = ""
    for name, v, colr, right in items:
        w = max(0.0, (v - vmin) / (vmax - vmin) * 100)
        line = f"<div class='avg' style='left:{(avg - vmin) / (vmax - vmin) * 100:.1f}%'></div>" if avg is not None else ""
        h += (f"<div class='br'><div class='bn'>{md(name)}</div><div class='bv'>{v:.0f}</div>"
              f"<div class='bk'><div class='bf' style='width:{w:.1f}%;background:{colr}'></div>{line}</div>"
              f"<div class='bx'>{md(right)}</div></div>")
    return h


def div_rows(items, lim):
    """HTML 가운데 0 기준 막대: items = [(이름, 값, 색, 오른쪽 글자)]"""
    h = ""
    for name, v, colr, right in items:
        w = min(abs(v) / lim * 50, 50)
        pos = f"left:50%;width:{w:.1f}%" if v >= 0 else f"left:{50 - w:.1f}%;width:{w:.1f}%"
        h += (f"<div class='dr'><div class='bn'>{md(name)}</div><div class='dk'><div class='zero'></div>"
              f"<div class='df' style='{pos};background:{colr}'></div></div><div class='bx'>{md(right)}</div></div>")
    return h


def layout(fig, h=320, **kw):
    base_ = dict(height=h, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", paper_bgcolor="white",
                 legend=dict(orientation="h", y=-0.2), font=dict(size=12, color="#333"))
    base_.update(kw)
    fig.update_layout(**base_)
    fig.update_xaxes(showgrid=True, gridcolor="#f0f0f0", zeroline=False)
    fig.update_yaxes(showgrid=True, gridcolor="#f0f0f0", zeroline=False)
    return fig


def short(trip):
    return trip.replace("Trip", "")


HEAT = {"겨울": "히터", "여름": "에어컨"}
SPEED_WORD = {"30 미만": "정체", "30~60": "중속", "60 이상": "고속"}

# ---------------- 화면 기본 ----------------
st.set_page_config(page_title="BMW i3 주행 조건별 에너지 소모", layout="wide", initial_sidebar_state="expanded")
st.markdown("""<style>
section[data-testid="stSidebar"]{background:#1f2430}
section[data-testid="stSidebar"] *{color:#e8eaee}
section[data-testid="stSidebar"] [data-baseweb="select"] > div,
section[data-testid="stSidebar"] [data-testid="stSelectbox"] [role="group"],
section[data-testid="stSidebar"] input{background:#2a3140 !important;color:#fff !important;-webkit-text-fill-color:#fff !important}
section[data-testid="stSidebar"] [data-baseweb="select"] *{color:#fff !important}
/* 사이드바 메뉴: 동그라미 없이 한 줄 메뉴, 선택된 메뉴만 밝은 띠 */
section[data-testid="stSidebar"] .stButton button{width:100%;justify-content:flex-start;border:none;border-radius:6px;
  background:transparent;padding:10px 12px;font-size:1rem;box-shadow:none}
section[data-testid="stSidebar"] .stButton button p{font-size:1rem;text-align:left}
section[data-testid="stSidebar"] .stButton button{justify-content:flex-start !important}
section[data-testid="stSidebar"] .stButton button > div{width:100%;justify-content:flex-start !important}
section[data-testid="stSidebar"] .stButton button > div > span{gap:10px}
section[data-testid="stSidebar"] .stButton button[kind="secondary"],
section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]{background:transparent;border-left:4px solid transparent}
section[data-testid="stSidebar"] .stButton button:hover{background:#2a3140}
section[data-testid="stSidebar"] .stButton button[kind="primary"],
section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]{background:#343c4d;border-left:4px solid #6fa3e0;font-weight:700}
section[data-testid="stSidebar"] .stButton{margin-bottom:-10px}
.sb-title{font-size:1.15rem;font-weight:700;margin:0 0 14px}
.sb-sec{font-size:.8rem;color:#9aa3ad !important;margin:18px 0 4px;letter-spacing:.05em}
.stApp{background:#f5f6f8}
.block-container{padding-top:2.6rem;max-width:1400px}
h1.ttl{font-size:2rem;font-weight:800;margin:0;padding:0;color:#1f2430}
.subttl{color:#666;font-size:.92rem;margin:2px 0 6px}
.sec{font-size:1.35rem;font-weight:700;color:#1f2430;margin:6px 0 2px}
.step{color:#888;font-size:.85rem;margin-bottom:6px}
hr.top{border:none;border-top:1px solid #e2e4e8;margin:6px 0 14px}
/* 흰 카드 */
[data-testid="stVerticalBlockBorderWrapper"]{background:#fff;border:1px solid #e6e8ec !important;border-radius:14px !important}
.kpi{background:#fff;border:1px solid #e6e8ec;border-radius:14px;padding:16px 20px;height:132px;box-sizing:border-box;overflow:hidden}
.lab{font-size:.85rem;color:#666}.sub{font-size:.82rem;color:#666;margin-top:2px}
.big{font-size:1.9rem;font-weight:800;line-height:1.3}.unit{font-size:1rem;font-weight:500;margin-left:4px;color:#444}
.bt{display:flex;justify-content:space-between;align-items:baseline;margin:2px 0 8px}
.bt span:first-child{font-size:1.05rem;font-weight:700;color:#1f2430}.btr{font-size:.8rem;color:#777}
.grp{font-size:.82rem;color:#555;margin:12px 0 2px}
.br,.dr{display:grid;grid-template-columns:150px 44px 1fr 120px;align-items:center;gap:8px;font-size:.88rem;margin:5px 0}
.cw .br{grid-template-columns:118px 36px 1fr 96px;gap:8px}.cw .bx{font-size:.76rem}
.dr{grid-template-columns:120px 1fr 70px}
.bn{color:#333;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.bv{font-weight:700;text-align:right}
.bk,.dk{position:relative;height:14px;background:#f1f2f5;border-radius:3px}
.bf{position:absolute;left:0;top:0;bottom:0;border-radius:3px}.df{position:absolute;top:0;bottom:0;border-radius:3px}
.avg{position:absolute;top:-6px;bottom:-6px;width:1.5px;background:#333}
.zero{position:absolute;left:50%;top:-4px;bottom:-4px;width:1px;background:#999}
.bx{color:#777;font-size:.8rem;text-align:right}
.rk{display:grid;grid-template-columns:22px 1fr 50px;gap:10px;align-items:center;margin:8px 0}
.rk1{display:grid;grid-template-columns:24px minmax(260px,38%) 1fr 46px;gap:12px;align-items:center;height:38px}
.rk1 .no{color:#666;font-size:.9rem}.rk1 .nm{font-size:.86rem;color:#333;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rk1 .nm small{color:#888;margin-left:4px}.rk1 .vv{font-weight:700;text-align:right}
[class*="st-key-pick_"] button{min-height:32px !important;height:32px;padding:0 10px !important;position:relative;top:8px}
[class*="st-key-pick_"] button p{font-size:.85rem}
.rk .no{color:#666;font-size:.9rem}.rk .nm{font-size:.85rem;color:#333;margin-bottom:3px}.rk .vv{font-weight:700;text-align:right}
.chip{display:inline-block;padding:6px 12px;border-radius:8px;font-size:.88rem;margin:0 6px 6px 0}
.banner{border-radius:12px;padding:16px 20px;margin-bottom:12px}
.st-key-alertbox{background:#fff8e6;border:1px solid #f3e2b3;border-radius:12px;padding:12px 18px}
.alab{font-weight:700;color:#5a4a1a;font-size:.92rem;white-space:nowrap}
.arz{font-size:.85rem;color:#5a4a1a;line-height:1.35}
.alab,.arz{position:relative;top:-8px}
[class*="st-key-ale_"] button{background:#fff !important;border:1.5px solid #e0a3ae !important;color:#b03a4e !important;border-radius:8px}
[class*="st-key-alw_"] button{background:#fff !important;border:1.5px solid #e6c97a !important;color:#8a6200 !important;border-radius:8px}
[class*="st-key-ale_"] button p,[class*="st-key-alw_"] button p{font-weight:700;font-size:.85rem;white-space:nowrap}
[class*="st-key-ale_"] button,[class*="st-key-alw_"] button{padding:0 6px !important}
.banner b{font-size:1.35rem;margin-right:10px}
.bt .badge{display:inline-block;padding:2px 10px;border-radius:6px;font-size:.78rem !important;font-weight:500 !important;margin-left:8px;vertical-align:middle}
table.cmp{width:100%;border-collapse:collapse;font-size:.88rem}
table.cmp th{color:#777;font-weight:500;text-align:right;border-bottom:1px solid #eee;padding:6px 4px}
table.cmp th:first-child,table.cmp td:first-child{text-align:left}
table.cmp td{text-align:right;border-bottom:1px solid #f2f2f2;padding:7px 4px}
.foot{color:#888;font-size:.78rem;margin-top:6px}
header[data-testid="stHeader"]{background:transparent;height:0}
[data-testid="stToolbar"]{top:4px}
/* 상단 메뉴·계절: 회색 바탕 안에 고른 것만 흰 칸 */
div[data-testid="stButtonGroup"] [role="radiogroup"]{background:#e8eaee;border-radius:12px;padding:4px;gap:2px}
div[data-testid="stButtonGroup"] button[role="radio"]{border:none !important;background:transparent !important;border-radius:9px !important;
  padding:8px 18px !important;color:#555 !important;box-shadow:none !important}
div[data-testid="stButtonGroup"] button p{font-size:.95rem}
div[data-testid="stButtonGroup"] button[aria-checked="true"]{background:#fff !important;color:#d23c3c !important;box-shadow:0 1px 3px rgba(0,0,0,.1) !important}
div[data-testid="stButtonGroup"] button[aria-checked="true"] p{font-weight:700;color:#d23c3c}
.st-key-seasonbox{align-items:flex-end}
.sl{font-size:.8rem;color:#666;margin-bottom:-6px;text-align:right;padding-right:8px}
.st-key-seasonbox label p{font-size:.8rem;color:#666}
</style>""", unsafe_allow_html=True)

S = st.session_state
NAV = ["1 전체 데이터", "2 에너지 소비 예측", "3 이탈 모니터링"]
ICON = [":material/analytics:", ":material/bolt:", ":material/monitor_heart:"]
seg_all = T["구간"]
S.setdefault("pg", NAV[0])
S.setdefault("season", "겨울")


def go_page(p):
    S["pg"] = p


def pick(season_, t_, sp_, sl_, lv_):   # 1페이지 순위에서 고른 조합 → 2페이지 조건에 넣고 이동
    S[f"temp_{season_}"], S["speed"], S["slope"], S[f"lv_{season_}_{t_}"] = t_, sp_, sl_, lv_
    S["pg"] = NAV[1]


def go_trip(season_, trip_):   # 1페이지 이탈 알림에서 고른 트립 → 3페이지에서 그 트립 1분 흐름
    S[f"trip_{season_}"] = trip_
    S["pg"] = NAV[2]


# ---- 사이드바: 페이지 메뉴 ----
sb = st.sidebar
sb.markdown("<div class='sb-title'>BMW i3 에너지 소모</div>", unsafe_allow_html=True)
for p_, ic_ in zip(NAV, ICON):
    sb.button(p_, icon=ic_, key=f"nav_{p_}", type="primary" if S["pg"] == p_ else "secondary",
              on_click=go_page, args=(p_,), width="stretch")
page = S["pg"]

# ---- 3페이지: 관리도에서 새 점을 누르면 그 트립을 아래 1분 흐름에 보여 줌 ----
if page == NAV[2]:
    _ev = S.get(f"cc_{S['season']}")
    _pts = _ev.selection.points if _ev and getattr(_ev, "selection", None) else []
    if _pts and _pts[0].get("customdata") is not None:
        _c = _pts[0]["customdata"][0] if isinstance(_pts[0]["customdata"], list) else _pts[0]["customdata"]
        if S.get(f"lastclick_{S['season']}") != _c:
            S[f"lastclick_{S['season']}"] = _c
            S[f"trip_{S['season']}"] = _c
st.markdown("<h1 class='ttl'>BMW i3 주행 조건별 에너지 소모</h1>", unsafe_allow_html=True)
st.markdown(f"<div class='subttl'>TUM 실주행 기록 · 학습 {seg_all['트립'].nunique()}트립, 1분 구간 {len(seg_all):,}개 "
            f"(겨울 {N_TRIPS['겨울']}트립 · 여름 {N_TRIPS['여름']}트립)</div>", unsafe_allow_html=True)
nl, nr = st.columns([3, 1])
with nr.container(key="seasonbox"):
    season = st.segmented_control("계절", ["겨울", "여름"], required=True, key="season", label_visibility="collapsed")
st.markdown("<hr class='top'>", unsafe_allow_html=True)
tag = " (참고)" if season == "여름" else ""

# ======================================================================
# 1 전체 데이터: 핵심 숫자 4개 · 이탈 알림 · 소모율 높은 조건 순위 · 정의
# ======================================================================
if page == NAV[0]:
    st.markdown("<div class='sec'>전체 데이터 한눈에 보기</div>"
                "<div class='step'>실제 주행 기록과 모델 검증 결과 → 조건을 골라 2 에너지 소비 예측으로</div>", unsafe_allow_html=True)
    seg = seg_all.copy()
    seg["시간h"] = np.where(seg["평균 속도(km/h)"] > 0.5, seg["이동 거리(km)"] / seg["평균 속도(km/h)"], 1 / 60)
    seg["냉난방Wh"] = seg["냉난방 전력(kW)"] * 1000 * seg["시간h"]
    tp = seg.groupby("트립").agg(계절=("계절", "first"), E=("실제 에너지(Wh)", "sum"), H=("냉난방Wh", "sum")).reset_index()
    tp["비중"] = tp["H"] / tp["E"] * 100
    other = "여름" if season == "겨울" else "겨울"
    CA = T["조건평균"]
    avg = {s_: CA[(CA["계절"] == s_) & (CA["조건 종류"] == "전체")].iloc[0] for s_ in ["겨울", "여름"]}
    a_s, a_o = avg[season]["실제 평균 소모율(Wh/km)"], avg[other]["실제 평균 소모율(Wh/km)"]
    sh = {s_: tp[tp["계절"] == s_]["비중"].median() for s_ in ["겨울", "여름"]}
    pf = T["성능"]
    m_ = pf[(pf["방법"] == PERF_MODEL) & (pf["계절"] == season)].iloc[0]
    b_ = pf[(pf["방법"] == PERF_BASE) & (pf["계절"] == season)].iloc[0]
    mg = T["관리도"][T["관리도"]["계절"] == season]
    out = mg[mg["판정"] != "정상"]

    # ---- 핵심 숫자 4개: 평균 소모율 → 난방 비중 → 예측 오차 → 이탈 트립 수 ----
    k = st.columns(4)
    kpi(k[0], "평균 소모율 (실측)", f"{a_s:.0f}", "Wh/km",
        f"{other}({a_o:.0f})보다 1 km당 {abs(a_s / a_o - 1) * 100:.0f}% {'더 씀' if a_s > a_o else '덜 씀'}")
    kpi(k[1], "냉난방 비중", f"{sh[season]:.1f}", "%", f"전체 소모 에너지 중 · {other} {sh[other]:.1f}%")
    kpi(k[2], "예측 오차 (모델 전체)", f"{m_['트립 MAPE']:.1f}", "%",
        f"트립 평균 오차율 · 계절 평균만 쓰면 {b_['트립 MAPE']:.1f}%")
    n_al, n_wa = int((mg["판정"] == "이상").sum()), int((mg["판정"] == "주의").sum())
    kpi(k[3], "이탈 트립 수", f"{len(out)}", f"/ {len(mg)}트립", f"이탈(±3σ) {n_al} · 주의(±2σ) {n_wa}",
        "#c0392b" if n_al else ("#b07d00" if n_wa else "#1f2430"))

    # ---- 하위 탭: 조건별 실제 소모율 / 소모율이 높은 조건 순위 ----
    st.write("")
    tab1, tab2 = st.tabs(["조건별 실제 소모율", "소모율이 높은 조건 순위"])
    with tab1:
        with st.container(border=True):
            box_title(st, "조건별 실제 평균 소모율 (Wh/km)", f"계절 평균 {a_s:.0f} Wh/km")
            fc = CA[(CA["계절"] == season) & (CA["조건 종류"] != "전체")]
            vmax = fc["실제 평균 소모율(Wh/km)"].max() * 1.12
            ORDER = {"속도대": SPEEDS, "경사": ["내리막", "평지", "오르막"], "외기온": TEMPS[season],
                     "출발 구분": ["출발 후 5분 이내", "5분 이후"]}
            NAME = {"냉난방": "냉난방", "속도대": "속도", "경사": "경사", "외기온": "출발 기온", "출발 구분": "출발 후 시간"}

            def group_html(g):
                d = fc[fc["조건 종류"] == g].copy()
                if d.empty:
                    return ""
                if g in ORDER:
                    d["o"] = d["조건 값"].map({v: i for i, v in enumerate(ORDER[g])})
                else:
                    d["o"] = d["조건 값"].map(lambda v: LEVELS.index(v.split(" ")[0]) if v.split(" ")[0] in LEVELS else 9)
                d = d.sort_values("o")
                span = d["실제 평균 소모율(Wh/km)"].max() - d["실제 평균 소모율(Wh/km)"].min()
                h = f"<div class='grp'><b>{NAME.get(g, g)}</b> · 최대 차이 {span:.0f} Wh/km</div>"
                items = []
                for _, r_ in d.iterrows():
                    v = r_["실제 평균 소모율(Wh/km)"]
                    nm = r_["조건 값"]
                    nm = TEMP_LABEL.get(nm, f"{SPEED_WORD[nm]} ({nm})" if nm in SPEED_WORD else nm)
                    if g == "냉난방":
                        nm = nm.replace(")", " kW)")
                    colr = "#d23c3c" if v > a_s * 1.05 else ("#8fb0de" if v < a_s * 0.95 else "#c9ccd4")
                    items.append((nm, v, colr, f"{int(r_['1분 구간수'])}구간 · {int(r_['트립수'])}트립"))
                return h + bar_rows(items, vmax, a_s)

            c1, c2 = st.columns(2, gap="large")
            c1.markdown("<div class='cw'>" + "".join(group_html(g) for g in ["냉난방", "경사", "외기온"]) + "</div>", unsafe_allow_html=True)
            c2.markdown("<div class='cw'>" + "".join(group_html(g) for g in ["속도대", "출발 구분"]) + "</div>", unsafe_allow_html=True)
            st.markdown("<div class='foot' style='margin-top:10px'>세로선 = 계절 평균. 빨강 = 평균보다 5% 넘게 많이 씀, 파랑 = 5% 넘게 적게 씀</div>",
                        unsafe_allow_html=True)

    with tab2:
            # ---- 탭 2: 소모율이 높은 조건 순위 (→ 예측: 2페이지로 조건 넘김) ----
        with st.container(border=True):
            cb = T["조합평균"]
            cb = cb[(cb["계절"] == season) & (cb["자료 부족"] == "아니오")].sort_values("실제 평균 소모율(Wh/km)", ascending=False)
            box_title(st, f"{season} 소모율이 높은 조건 순위", "실제 평균 Wh/km · 30구간·5트립 이상 조합 · '예측'을 누르면 2페이지로")
            vmax = cb["실제 평균 소모율(Wh/km)"].max() * 1.15
            for i, (_, r_) in enumerate(cb.iterrows(), 1):
                v = r_["실제 평균 소모율(Wh/km)"]
                lv_ = r_["냉난방"].split(" ")[0]
                colr = "#d23c3c" if v > a_s * 1.04 else ("#8fb0de" if v < a_s * 0.95 else "#c9ccd4")
                nm = (f"{TEMP_LABEL[r_['외기온 단계']]} · {SPEED_WORD[r_['속도대']]} · {r_['경사 단계']} · {HEAT[season]} {lv_}"
                      f"<small>{int(r_['1분 구간수'])}구간 · {int(r_['트립수'])}트립</small>")
                q1, q2 = st.columns([9, 1], vertical_alignment="center", gap="small")
                q1.markdown(f"<div class='rk1'><div class='no'>{i}</div><div class='nm'>{md(nm)}</div>"
                            f"<div class='bk'><div class='bf' style='width:{v / vmax * 100:.1f}%;background:{colr}'></div>"
                            f"<div class='avg' style='left:{a_s / vmax * 100:.1f}%'></div></div><div class='vv'>{v:.0f}</div></div>",
                            unsafe_allow_html=True)
                q2.button("예측", icon=":material/arrow_forward:", key=f"pick_{season}_{i}", on_click=pick,
                          args=(season, r_["외기온 단계"], r_["속도대"], r_["경사 단계"], lv_), width="stretch")
            st.markdown(f"<div class='foot'>세로선 = {season} 평균 {a_s:.0f} Wh/km. 빨강 = 평균보다 4% 넘게 높음, 파랑 = 5% 넘게 낮음.</div>",
                        unsafe_allow_html=True)

    # ---- 하단: 이탈 알림 (트립 버튼 → 3 이탈 모니터링) ----
    st.write("")
    if len(out):
        sg = seg[seg["계절"] == season]
        tt = sg.groupby("트립")["시간h"].sum()
        feat = pd.DataFrame({
            "고속": sg[sg["속도대"] == "60 이상"].groupby("트립")["시간h"].sum().reindex(tt.index, fill_value=0) / tt * 100,
            "정체": sg[sg["속도대"] == "30 미만"].groupby("트립")["시간h"].sum().reindex(tt.index, fill_value=0) / tt * 100,
            "출발": sg[sg["출발 후 5분 이내"]].groupby("트립")["실제 에너지(Wh)"].sum().reindex(tt.index, fill_value=0)
                    / sg.groupby("트립")["실제 에너지(Wh)"].sum() * 100,
            "냉난방": sg.groupby("트립")["냉난방 전력(kW)"].mean(),
            "오르막": sg[sg["경사 단계"] == "오르막"].groupby("트립")["이동 거리(km)"].sum().reindex(tt.index, fill_value=0)
                      / sg.groupby("트립")["이동 거리(km)"].sum() * 100,
            "거리": sg.groupby("트립")["이동 거리(km)"].sum(),
            "기온": sg.groupby("트립")["외기온(°C)"].first(),
        })
        zs = (feat - feat.median()) / feat.std().replace(0, 1)

        def reasons(t):   # 계절 안에서 1σ 넘게 다른 조건 2개까지 (원인 후보일 뿐, 단정하지 않음)
            f_, z_ = feat.loc[t], zs.loc[t]
            words = {"고속": lambda v, z: f"고속 주행 많음({v:.0f}%)" if z > 0 else None,
                     "정체": lambda v, z: f"정체 많음({v:.0f}%)" if z > 0 else None,
                     "출발": lambda v, z: f"출발 직후 비중 큼({v:.0f}%)" if z > 0 else None,
                     "냉난방": lambda v, z: f"{HEAT[season]} 많이 씀({v:.2f} kW)" if z > 0 else f"{HEAT[season]} 적게 씀({v:.2f} kW)",
                     "오르막": lambda v, z: f"오르막 많음({v:.0f}%)" if z > 0 else None,
                     "거리": lambda v, z: f"긴 트립({v:.1f} km)" if z > 0 else f"짧은 트립({v:.1f} km)",
                     "기온": lambda v, z: f"추운 날({v:.1f}°C)" if z < 0 else f"따뜻한 날({v:.1f}°C)"}
            r_ = [words[k_](f_[k_], z_[k_]) for k_ in z_.abs().sort_values(ascending=False).index if abs(z_[k_]) >= 1]
            r_ = [x for x in r_ if x][:2]
            return ", ".join(r_) if r_ else "뚜렷하게 다른 조건 없음"

        rows = out.assign(_o=out["판정"].map({"이상": 0, "주의": 1})).sort_values(["_o", "차이(%)"])
        with st.container(key="alertbox"):
            items = list(rows[["트립", "판정", "차이(%)"]].values)
            for i0 in range(len(items)):
                chunk = items[i0:i0 + 1]
                spec = [0.8, 1.4, 5.2, 1.3]
                cs = st.columns(spec, vertical_alignment="center", gap="small")
                cs[0].markdown(f"<div class='alab'>이탈 알림{tag}</div>" if i0 == 0 else "", unsafe_allow_html=True)
                for j, (t, jd, v) in enumerate(chunk):
                    kind = "e" if jd == "이상" else "w"
                    cs[1 + 2 * j].button(f"{short(t)} {'이탈' if jd == '이상' else '주의'} ({v:+.1f}%)", key=f"al{kind}_{season}_{t}",
                                         on_click=go_trip, args=(season, t), width="stretch")
                    cs[2 + 2 * j].markdown(f"<div class='arz'>원인 후보: {reasons(t)}</div>", unsafe_allow_html=True)
                if i0 == 0:
                    cs[-1].markdown("<div class='arz' style='color:#8a7a55;text-align:right'>누르면 ③에서 자세히</div>", unsafe_allow_html=True)
    else:
        st.markdown(f"<div class='banner' style='background:#e8f4ea;color:#2e7d32;padding:12px 18px'>"
                    f"{season} {len(mg)}트립 모두 정상 범위 안이에요.</div>", unsafe_allow_html=True)

    # ---- 하단: 소모율 정의와 사용 트립 수 ----
    st.markdown(f"<div class='foot' style='margin-top:14px'>소모율(Wh/km) = 배터리 전압 × 전류로 구한 순소비 에너지 ÷ 이동 거리 (회생으로 되찾은 에너지를 뺀 순소비, 1분 구간을 합산). "
                f"SoC 1%p = {WH:.0f} Wh. 사용 데이터: {seg_all['트립'].nunique()}트립 (겨울 {N_TRIPS['겨울']} · 여름 {N_TRIPS['여름']}), "
                f"1분 구간 {len(seg_all):,}개. 예측 오차는 트립 하나씩 빼고 검증한 값이에요.</div>", unsafe_allow_html=True)

# ======================================================================
# 2 에너지 소비 예측: ① 얼마나 쓰나 → ② 믿어도 되나
# ======================================================================
elif page == NAV[1]:
    st.markdown("<div class='sec'>이 조건으로 얼마나 쓰고 어디까지 가나</div>"
                "<div class='step'>① 이 조건이면 얼마나 쓰나 → ② 그 숫자를 믿어도 되나</div>", unsafe_allow_html=True)
    c = T["조건"]
    F_, M_ = st.columns([1, 3], gap="medium")
    with F_.container(border=True):
        temp = st.selectbox("출발 기온", TEMPS[season], index=1, format_func=TEMP_LABEL.get, key=f"temp_{season}")
        speed = st.selectbox("주행 속도", SPEEDS, index=1, key="speed",
                             format_func=lambda x: f"{SPEED_WORD[x]} ({SPEED_LABEL[x]})")
        slope = st.selectbox("경사", SLOPES, index=1, key="slope", format_func=lambda x: "평지 (±0.7%)" if x == "평지" else x)
        auto_lv = c[(c["계절"] == season) & (c["외기온 단계"] == temp) & (c["자동 기본값"] == "예")]["5분 이후 난방"].iloc[0]
        lv_kw = {lv: c[(c["계절"] == season) & (c["5분 이후 난방"] == lv)]["5분 이후 난방 전력(kW)"].iloc[0] for lv in LEVELS}
        level = st.selectbox("5분 이후 냉난방", LEVELS, index=LEVELS.index(auto_lv), key=f"lv_{season}_{temp}",
                             format_func=lambda x: f"{x} ({lv_kw[x]:.2f} kW)" + (" · 기본값" if x == auto_lv else ""))
        dist = st.number_input("운행 거리 (km)", 1, 100, 30, 1, key="dist")
        soc = st.slider("출발 잔량 (%)", 0, 100, 80, key="soc")
        st.markdown("<div class='foot'>출발 후 5분 냉난방은 자동 계산(과거 상위 90% 전력). 냉난방 기본값 = 이 기온에서 가장 흔했던 단계.</div>",
                    unsafe_allow_html=True)
    reserve = int(GREEN)   # 도착 때 남길 최소 SoC 20% 고정
    r = cond_row(season, temp, speed, slope, level)
    n_seg, n_trip, few = int(r["학습 구간수"]), int(r["학습 트립수"]), r["자료 부족"] == "예"
    drive_wh, h5, hl, minutes = energy(r, dist)
    tot = drive_wh + h5 + hl
    use_p = tot / WH
    arr_p = soc - use_p
    need = use_p + reserve
    mx = max_distance(r, soc, reserve)
    mx0 = max_distance(r, soc, 0)
    sig, sig_c, sig_bg = signal(arr_p)
    with M_:
        msg = {"갈 수 있음": f"도착 후 {GREEN:.0f}% 이상 남음", "주의": f"도착 잔량 {RED:.0f}~{GREEN:.0f}%",
               "충전 먼저": f"도착 잔량 {RED:.0f}% 미만"}[sig]
        st.markdown(f"<div class='banner' style='background:{sig_bg};color:{sig_c}'><b>{sig}</b>{msg}"
                    + (f" · 학습 자료가 적은 조건({n_seg}구간·{n_trip}트립)이라 참고값" if few else "") + f"{tag}</div>",
                    unsafe_allow_html=True)
        k = st.columns(4 if arr_p < reserve else 3)
        kpi(k[0], "필요 에너지", f"{tot / 1000:.2f}", "kWh", f"배터리 {use_p:.1f}%p · 약 {minutes:.0f}분 운전")
        kpi(k[1], "도착 SoC", f"{arr_p:.1f}", "%", f"출발 {soc}%에서 {dist} km 뒤", sig_c)
        kpi(k[2], "갈 수 있는 최대 거리", f"{mx:.0f}", "km", f"잔량 {reserve}% 남김 · 0%까지 {mx0:.0f} km")
        if arr_p < reserve:   # 현재 SoC가 모자랄 때만
            kpi(k[3], "필요한 최소 출발 SoC", f"{need:.0f}", "%", f"지금보다 {need - soc:.0f}%p 더 충전" if need <= 100
                else "100%로도 모자람 → 중간 충전", "#c0392b")
        st.write("")
        with st.container(border=True):
            box_title(st, "① 거리별 도착 SoC", f"냉난방이 필요 에너지의 {(h5 + hl) / tot * 100:.0f}%")
            Ls = np.arange(0, 101, 1.0)
            sp = [soc - used_pct(r, L) for L in Ls]
            f = go.Figure()
            f.add_hrect(y0=-100, y1=RED, fillcolor="#c0392b", opacity=.06, line_width=0)
            f.add_hrect(y0=RED, y1=GREEN, fillcolor="#e0a100", opacity=.07, line_width=0)
            f.add_trace(go.Scatter(x=Ls, y=sp, line=dict(color=BLUE, width=3), hovertemplate="%{x:.0f} km → 도착 %{y:.1f}%<extra></extra>"))
            f.add_hline(y=reserve, line=dict(color="#555", dash="dot"), annotation_text=f"남길 잔량 {reserve}%")
            f.add_vline(x=dist, line=dict(color="#222"), annotation_text=f"{dist} km")
            if 0 < mx <= 100:
                f.add_vline(x=mx, line=dict(color=BLUE, dash="dot"), annotation_text=f"최대 {mx:.0f} km", annotation_position="bottom right")
            layout(f, 280, xaxis_title="운행 거리 (km)", yaxis_title="도착 SoC (%)", showlegend=False, margin=dict(l=10, r=10, t=10, b=10))
            f.update_yaxes(range=[min(-5, min(sp) - 2), 100])
            st.plotly_chart(f, width="stretch", config={"displayModeBar": False})
        st.write("")
        with st.container(border=True):
            parts = [("주행", drive_wh, "#8a8d99"), ("출발 5분 냉난방", h5, "#d23c3c"), ("5분 이후 냉난방", hl, "#e88b87")]
            bar = "".join(f"<div style='width:{w / tot * 100:.2f}%;background:{cl};color:#fff;text-align:center;font-size:.8rem;"
                          f"line-height:28px;overflow:hidden;white-space:nowrap'>{w / tot * 100:.0f}%</div>" for _, w, cl in parts if w > 0)
            leg = " &nbsp; ".join(f"<span style='color:{cl}'>■</span> {n_} <b>{w / tot * 100:.0f}%</b> ({w / 1000:.2f} kWh)" for n_, w, cl in parts)
            st.markdown(f"<div class='bt'><span>에너지가 어디에 쓰이나</span><span class='btr'>{dist} km · 합계 {tot / 1000:.2f} kWh</span></div>"
                        f"<div style='display:flex;gap:2px;border-radius:6px;overflow:hidden'>{bar}</div>"
                        f"<div class='sub' style='margin-top:8px;font-size:.88rem'>{leg}</div>", unsafe_allow_html=True)
        st.write("")
        with st.container(border=True):
            box_title(st, "② 예측 근거", "출발 5분 제외 · 같은 계절 기준")
            a1, a2, a3 = st.columns([5, 3, 3], gap="large")
            # 영향 요인
            cs = c[(c["계절"] == season) & (c["경사 단계"] == "평지") & (c["5분 이후 난방"] == "보통")]
            D = cs.pivot(index="외기온 단계", columns="속도대", values="주행 소모율 일반(Wh/km)")
            V = cs.groupby("속도대")["속도대 평균 속도(km/h)"].first()
            P = {lv: c[(c["계절"] == season) & (c["5분 이후 난방"] == lv)]["5분 이후 난방 전력(kW)"].iloc[0] for lv in LEVELS}
            Pbar, inv_bar = np.mean(list(P.values())), np.mean([1 / V[s_] for s_ in SPEEDS])
            base = D.values.mean() + Pbar * 1000 * inv_bar
            FAC = [(f"출발 기온 {TEMP_LABEL[temp]}", D.loc[temp].mean() - D.values.mean()),
                   (f"속도 {SPEED_WORD[speed]}", (D.loc[temp, speed] - D.loc[temp].mean()) + Pbar * 1000 * (1 / V[speed] - inv_bar)),
                   (f"냉난방 {level}", (P[level] - Pbar) * 1000 / V[speed]),
                   (f"경사 {slope}", r["주행 소모율 일반(Wh/km)"] - D.loc[temp, speed])]
            tot_ = sum(v for _, v in FAC)
            pred_rate = base + tot_
            lim = max(max(abs(v) for _, v in FAC), abs(tot_)) * 1.1 + 1
            items = [(n_, v, "#d9822b" if v > 0 else "#4f8a2a", f"{v:+.0f} ({v / base * 100:+.0f}%)")
                     for n_, v in sorted(FAC, key=lambda x: abs(x[1]), reverse=True)]
            items.append((f"합계 → 예측 {pred_rate:.0f}", tot_, BLUE, f"{tot_:+.0f} ({tot_ / base * 100:+.0f}%)"))
            a1.markdown(f"<div class='lab'><b>영향 요인</b> · {season} 기준 평균 {base:.0f} Wh/km를 고른 조건이 바꾸는 정도 (Wh/km)</div>"
                        + div_rows(items, lim), unsafe_allow_html=True)
            # 비슷한 과거 구간 (출발 5분 이후 1분 구간, 30구간·5트립이 안 되면 조건을 넓힘)
            sg = seg_all
            base_q = (sg["계절"] == season) & (~sg["출발 후 5분 이내"].astype(str).str.lower().eq("true"))
            lvf = LEVEL_FULL[season][level]
            steps = [("기온·속도·경사·냉난방 모두 같음", (sg["외기온 단계"] == temp) & (sg["속도대"] == speed) &
                      (sg["경사 단계"] == slope) & (sg["냉난방 단계"] == lvf)),
                     ("경사만 빼고 같음", (sg["외기온 단계"] == temp) & (sg["속도대"] == speed) & (sg["냉난방 단계"] == lvf)),
                     ("속도·냉난방만 같음", (sg["속도대"] == speed) & (sg["냉난방 단계"] == lvf))]
            for how, q in steps:
                sim = sg[base_q & q]
                if len(sim) >= 30 and sim["트립"].nunique() >= 5:
                    break
            if len(sim):
                real = sim["실제 에너지(Wh)"].sum() / sim["이동 거리(km)"].sum()
                a2.markdown(f"<div class='lab'><b>비슷한 과거 구간의 실제 소모율</b></div>"
                            f"<div class='big' style='margin-top:6px'>{real:.0f}<span class='unit'>Wh/km</span></div>"
                            f"<div class='sub'>이 화면 예측 {pred_rate:.0f} · 차이 {(pred_rate / real - 1) * 100:+.0f}%</div>"
                            f"<div class='sub' style='margin-top:6px'>{how} · {len(sim)}구간 · {sim['트립'].nunique()}트립</div>",
                            unsafe_allow_html=True)
                mae_c = sim["오차"].abs().mean()
                ok = len(sim) >= 30 and sim["트립"].nunique() >= 5
                a3.markdown(f"<div class='lab'><b>예측 신뢰도 (이 조건 기준)</b></div>"
                            f"<div class='big' style='margin-top:6px'>±{mae_c:.0f}<span class='unit'>Wh/km</span></div>"
                            f"<div class='sub'>1분 구간 평균 오차 (MAE) · 실제의 {mae_c / real * 100:.0f}%</div>"
                            f"<div class='sub' style='margin-top:6px'>표본 {len(sim)}구간 · {sim['트립'].nunique()}트립"
                            + ("" if ok else " · <span style='color:#c0392b'>표본 적음(30구간·5트립 미만), 참고용</span>") + "</div>",
                            unsafe_allow_html=True)
            else:
                a2.markdown("<div class='lab'><b>비슷한 과거 구간</b></div><div class='sub'>비슷한 구간이 없어요.</div>", unsafe_allow_html=True)
                a3.markdown("<div class='lab'><b>예측 신뢰도</b></div><div class='sub'>표본이 없어 계산할 수 없어요.</div>", unsafe_allow_html=True)
            st.markdown("<div class='foot'>비슷한 과거 구간·신뢰도는 출발 5분 이후 1분 구간 기준. 오차는 트립 하나씩 빼고 학습한 최종 모델 예측과 실제의 차이예요. "
                        "1분 구간은 짧아서 트립 전체 오차(① 전체 데이터의 예측 오차)보다 크게 나와요.</div>", unsafe_allow_html=True)


# ======================================================================
# 3 이탈 모니터링: ③ 틀리는 곳·소비가 높았던 구간
# ======================================================================
else:
    st.markdown("<div class='sec'>정상 범위를 벗어난 트립과 구간</div>"
                "<div class='step'>③ 예측이 틀리는 곳은 어디인가 · 소비가 높았던 구간은 어디인가. 고장 기록이 없어 '이상'이라 단정하지 않아요"
                + (" · 여름은 모델이 기준선보다 6%만 나아서 참고용" if season == "여름" else "") + "</div>", unsafe_allow_html=True)
    mg = T["관리도"][T["관리도"]["계절"] == season].reset_index(drop=True)
    seg = seg_all[seg_all["계절"] == season]
    hi_e = seg[seg["에너지 판정"] == "많이 씀"]
    fast = seg[seg["SoC 판정"] == "빨리 줄어듦"]
    z = mg.iloc[0]
    out = mg[mg["판정"] != "정상"]
    o_txt = ", ".join(f"{short(t)} {'이탈' if j == '이상' else j}" for t, j in out[["트립", "판정"]].values) or "없음"
    sp_top = fast["속도대"].value_counts()
    f_txt = f" (대부분 {SPEED_WORD[sp_top.index[0]]})" if len(fast) and sp_top.iloc[0] / len(fast) >= .6 else ""
    st.markdown(f"<span class='chip' style='background:#fbe3e1;color:#b03a2e'>벗어난 트립 {len(out)} / {len(mg)} ({o_txt})</span>"
                f"<span class='chip' style='background:#fbe3e1;color:#b03a2e'>에너지를 많이 쓴 1분 구간 {len(hi_e)} / {len(seg)}</span>"
                f"<span class='chip' style='background:#fdf1d3;color:#9a6b00'>SoC가 빨리 줄어든 1분 구간 {len(fast)}{f_txt}</span>",
                unsafe_allow_html=True)

    trips = mg["트립"].tolist()
    tkey = f"trip_{season}"
    if tkey not in S:   # 처음엔 이탈 → 주의 → 차이가 가장 큰 트립
        S[tkey] = (out.assign(_o=out["판정"].map({"이상": 0, "주의": 1})).sort_values("_o")["트립"].iloc[0] if len(out)
                   else mg.loc[mg["차이(%)"].abs().idxmax(), "트립"])
    if S[tkey] not in trips:
        S[tkey] = trips[0]
    trip = S[tkey]

    with st.container(border=True):
        box_title(st, "트립별 예측 대비 실제 소모 (%)", f"<span style='color:{BLUE}'>●</span> 정상 &nbsp;<span style='color:#e0a100'>●</span> 주의(±2σ) &nbsp;"
                  f"<span style='color:#c0392b'>●</span> 이탈(±3σ) &nbsp;○ 경계 근처 &nbsp;◯ 선택한 트립")
        f = go.Figure()
        f.add_hrect(y0=z["경고상"], y1=z["UCL"], fillcolor="#c0392b", opacity=.06, line_width=0)
        f.add_hrect(y0=z["LCL"], y1=z["경고하"], fillcolor="#c0392b", opacity=.06, line_width=0)
        for y, dsh in [(z["UCL"], "dash"), (z["LCL"], "dash"), (z["경고상"], "dot"), (z["경고하"], "dot")]:
            f.add_hline(y=y, line=dict(color="#c0392b", dash=dsh, width=1))
        f.add_hline(y=z["중심선"], line=dict(color="#666", width=1))
        x = [short(t) for t in mg["트립"]]
        for j in ["정상", "주의", "이상"]:
            s_ = mg[(mg["판정"] == j) & (mg["경계 근처"] != "예")]
            lab = [f"{short(t)} {v:+.1f}%" if j != "정상" else "" for t, v in s_[["트립", "차이(%)"]].values]
            f.add_trace(go.Scatter(x=[short(t) for t in s_["트립"]], y=s_["차이(%)"], mode="markers+text", text=lab,
                                   textposition="middle right", textfont=dict(size=11, color="#555"),
                                   marker=dict(size=11, color=JUDGE_COLOR[j]), customdata=s_[["트립", "실제(Wh/km)", "예측(Wh/km)"]],
                                   hovertemplate="%{customdata[0]}<br>차이 %{y:+.1f}%<br>실제 %{customdata[1]:.0f} · 예측 %{customdata[2]:.0f} Wh/km<extra></extra>"))
        nb = mg[mg["경계 근처"] == "예"]
        if len(nb):
            f.add_trace(go.Scatter(x=[short(t) for t in nb["트립"]], y=nb["차이(%)"], mode="markers+text",
                                   marker=dict(size=11, color="white", line=dict(color=JUDGE_COLOR[nb['판정'].iloc[0]] if nb['판정'].iloc[0] != "정상" else BLUE, width=2)),
                                   text=[f"{short(t)} {v:+.1f}%" for t, v in nb[["트립", "차이(%)"]].values], textposition="middle right",
                                   textfont=dict(size=11, color="#555"), customdata=nb[["트립", "실제(Wh/km)", "예측(Wh/km)"]],
                                   hovertemplate="%{customdata[0]} (경계 근처)<br>차이 %{y:+.1f}%<extra></extra>"))
        sel = mg[mg["트립"] == trip]
        f.add_trace(go.Scatter(x=[short(trip)], y=sel["차이(%)"], mode="markers", hoverinfo="skip",
                               marker=dict(size=19, color="rgba(0,0,0,0)", line=dict(color="#222", width=2.5))))
        layout(f, 330, showlegend=False, margin=dict(l=10, r=10, t=10, b=10), yaxis_title="예측 대비 (%)")
        f.update_yaxes(ticksuffix="%", range=[min(z["LCL"], mg["차이(%)"].min()) - 8, max(z["UCL"], mg["차이(%)"].max()) + 8])
        f.update_xaxes(showgrid=False, showticklabels=False, categoryorder="array", categoryarray=x)
        st.plotly_chart(f, width="stretch", on_select="rerun", selection_mode="points", key=f"cc_{season}", config={"displayModeBar": False})
        st.markdown("<div class='foot'>위쪽 = 예측보다 많이 씀, 아래쪽 = 적게 씀(기록 확인 대상) · 트립 이름 순 · 점을 누르면 아래 1분 흐름이 그 트립으로 바뀌어요</div>",
                    unsafe_allow_html=True)

    st.write("")
    tr = mg[mg["트립"] == trip].iloc[0]
    ts = seg[seg["트립"] == trip].sort_values("구간번호")
    n_hi, n_fast = int((ts["에너지 판정"] == "많이 씀").sum()), int((ts["SoC 판정"] == "빨리 줄어듦").sum())
    L_, R_ = st.columns([3, 2], gap="medium")
    with L_.container(border=True):
        box_title(st, f"{trip} 1분 단위 흐름 · 실제 {tr['실제(Wh/km)']:.0f} / 예측 {tr['예측(Wh/km)']:.0f} Wh/km",
                  "막대 = 실제, 선 = 예측, ▼ = SoC 빨리 줄어듦")
        if len(ts):
            fs = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.1, row_heights=[0.62, 0.38],
                               specs=[[{}], [{"secondary_y": True}]])
            colr = ts["에너지 판정"].map({"정상": "#a9bfe0", "적게 씀": "#7fae5a", "많이 씀": "#d23c3c"})
            hov = (ts["외기온 단계"].map(TEMP_LABEL) + " · " + ts["속도대"].map(SPEED_LABEL) + " · " + ts["경사 단계"] + " · 냉난방 "
                   + ts["냉난방 단계"].str.split(" ").str[0] + "<br>에너지 판정: " + ts["에너지 판정"] + " · SoC 판정: " + ts["SoC 판정"].fillna("-"))
            fs.add_trace(go.Bar(x=ts["구간번호"], y=ts["실제 에너지(Wh)"], marker_color=colr, name="실제 에너지", customdata=hov,
                                hovertemplate="%{x}분째 실제 %{y:.0f} Wh<br>%{customdata}<extra></extra>"), row=1, col=1)
            fs.add_trace(go.Scatter(x=ts["구간번호"], y=ts["예측 에너지(Wh)"], mode="lines+markers", line=dict(color="#333", width=1.5),
                                    marker=dict(size=4), name="예측 에너지", hovertemplate="%{x}분째 예측 %{y:.0f} Wh<extra></extra>"), row=1, col=1)
            fz = ts[ts["SoC 판정"] == "빨리 줄어듦"]
            if len(fz):
                fs.add_trace(go.Scatter(x=fz["구간번호"], y=fz["실제 에너지(Wh)"] * 1.08 + 5, mode="markers", name="SoC 빨리 줄어듦",
                                        marker=dict(symbol="triangle-down", size=11, color="#9a6b00"),
                                        hovertemplate="%{x}분째 SoC가 에너지보다 빨리 줄어듦<extra></extra>"), row=1, col=1)
            fs.add_trace(go.Scatter(x=ts["구간번호"], y=ts["평균 속도(km/h)"], mode="lines", line=dict(color="#555", width=2), name="속도 (km/h)",
                                    hovertemplate="%{x}분째 %{y:.0f} km/h<extra></extra>"), row=2, col=1)
            fs.add_trace(go.Bar(x=ts["구간번호"], y=ts["냉난방 전력(kW)"], marker_color="#e8b27a", opacity=.6, name="냉난방 (kW)",
                                hovertemplate="%{x}분째 냉난방 %{y:.2f} kW<extra></extra>"), row=2, col=1, secondary_y=True)
            layout(fs, 430, margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=-0.15))
            fs.update_xaxes(title_text="출발 후 경과 시간 (분)", row=2, col=1)
            fs.update_yaxes(title_text="에너지 (Wh)", row=1, col=1)
            fs.update_yaxes(title_text="속도", row=2, col=1)
            fs.update_yaxes(title_text="냉난방 kW", row=2, col=1, secondary_y=True, showgrid=False)
            st.plotly_chart(fs, width="stretch", key=f"seg_{trip}", config={"displayModeBar": False})
        else:
            st.caption("이 트립은 1분 구간 자료가 없어요.")

    with R_.container(border=True):
        jd = tr["판정"].replace("이상", "이탈")
        jc = {"정상": ("#e8eef8", BLUE), "주의": ("#fdf1d3", "#9a6b00"), "이탈": ("#fbe3e1", "#b03a2e")}[jd]
        st.markdown(f"<div class='bt'><span>이 트립 요약<span class='badge' style='background:{jc[0]};color:{jc[1]}'>{jd} · 예측보다 "
                    f"{abs(tr['차이(%)']):.0f}% {'많이' if tr['차이(%)'] > 0 else '적게'} 씀</span></span></div>", unsafe_allow_html=True)
        rows = [("거리", "거리(km)", "{:.1f} km"), ("시간", "시간(분)", "{:.0f}분"), ("평균 속도", "평균 속도(km/h)", "{:.0f} km/h"),
                ("냉난방 전력", "냉난방(kW)", "{:.2f} kW"), ("외기온", "외기온(°C)", "{:.1f}°C"),
                ("출발 배터리 온도", "출발 배터리(°C)", "{:.0f}°C"), ("경사 평균", "경사 평균(%)", "{:+.2f}%")]
        mean_ = mg.mean(numeric_only=True)
        diff = []
        html = "<table class='cmp'><tr><th>조건</th><th>이 트립</th><th>계절 평균</th></tr>"
        for nm, col, fmt in rows:
            v, m = tr[col], mean_[col]
            big_ = col not in ("경사 평균(%)", "외기온(°C)") and m and abs(v / m - 1) >= 0.4
            if col == "외기온(°C)":
                big_ = abs(v - m) >= 3
            if big_:
                diff.append(f"{nm} {fmt.format(v)} (평균 {fmt.format(m)})")
            style = " style='color:#c0392b;font-weight:700'" if big_ else ""
            html += f"<tr><td>{nm}</td><td{style}>{fmt.format(v)}</td><td>{fmt.format(m)}</td></tr>"
        html += (f"<tr><td>많이 쓴 1분 구간</td><td>{n_hi}개</td><td>-</td></tr>"
                 f"<tr><td>SoC 빨리 줄어든 1분 구간</td><td>{n_fast}개</td><td>-</td></tr></table>")
        st.markdown(f"<div class='sub' style='margin-bottom:8px'>계절 평균과 크게 다른 조건: {md(', '.join(diff)) if diff else '없음'}</div>"
                    + html, unsafe_allow_html=True)
        st.markdown("<div class='foot'>빨강 = 계절 평균과 40% 넘게(외기온은 3°C 넘게) 다름. 원인이라고 단정하지 않고 함께 볼 조건이에요.</div>",
                    unsafe_allow_html=True)
