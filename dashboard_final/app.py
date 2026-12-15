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
.kpi{background:#fff;border:1px solid #e6e8ec;border-radius:14px;padding:16px 20px;height:100%}
.lab{font-size:.85rem;color:#666}.sub{font-size:.82rem;color:#666;margin-top:2px}
.big{font-size:1.9rem;font-weight:800;line-height:1.3}.unit{font-size:1rem;font-weight:500;margin-left:4px;color:#444}
.bt{display:flex;justify-content:space-between;align-items:baseline;margin:2px 0 8px}
.bt span:first-child{font-size:1.05rem;font-weight:700;color:#1f2430}.btr{font-size:.8rem;color:#777}
.grp{font-size:.82rem;color:#555;margin:12px 0 2px}
.br,.dr{display:grid;grid-template-columns:150px 44px 1fr 120px;align-items:center;gap:8px;font-size:.88rem;margin:5px 0}
.dr{grid-template-columns:120px 1fr 70px}
.bn{color:#333;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.bv{font-weight:700;text-align:right}
.bk,.dk{position:relative;height:14px;background:#f1f2f5;border-radius:3px}
.bf{position:absolute;left:0;top:0;bottom:0;border-radius:3px}.df{position:absolute;top:0;bottom:0;border-radius:3px}
.avg{position:absolute;top:-6px;bottom:-6px;width:1.5px;background:#333}
.zero{position:absolute;left:50%;top:-4px;bottom:-4px;width:1px;background:#999}
.bx{color:#777;font-size:.8rem;text-align:right}
.rk{display:grid;grid-template-columns:22px 1fr 50px;gap:10px;align-items:center;margin:8px 0}
.rk .no{color:#666;font-size:.9rem}.rk .nm{font-size:.85rem;color:#333;margin-bottom:3px}.rk .vv{font-weight:700;text-align:right}
.chip{display:inline-block;padding:6px 12px;border-radius:8px;font-size:.88rem;margin:0 6px 6px 0}
.banner{border-radius:12px;padding:16px 20px;margin-bottom:12px}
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
NAV = ["1 전체 분석", "2 에너지 소비 예측", "3 이탈 모니터링"]
ICON = [":material/analytics:", ":material/bolt:", ":material/monitor_heart:"]
SUBS = {NAV[0]: ["조건별 소모율", "조건 조합 순위", "계절·냉난방 비교"],
        NAV[1]: ["예측 결과", "소모율 높은 조합에서 고르기"],
        NAV[2]: ["트립 관리도", "선택한 트립 1분 흐름"]}
SUBKEY = {NAV[0]: "p1tab", NAV[1]: "p2tab", NAV[2]: "p3tab"}
seg_all = T["구간"]
S.setdefault("pg", NAV[0])
S.setdefault("season", "겨울")


def go_page(p):
    S["pg"] = p


# ---- 사이드바: 페이지 메뉴 ----
sb = st.sidebar
sb.markdown("<div class='sb-title'>BMW i3 에너지 소모</div>", unsafe_allow_html=True)
for p_, ic_ in zip(NAV, ICON):
    sb.button(p_, icon=ic_, key=f"nav_{p_}", type="primary" if S["pg"] == p_ else "secondary",
              on_click=go_page, args=(p_,), width="stretch")
page = S["pg"]

# ---- 3페이지: 관리도에서 새 점을 누르면 그 트립을 고르고 '1분 흐름' 탭으로 (탭 위젯을 그리기 전에 처리) ----
if page == NAV[2]:
    _ev = S.get(f"cc_{S['season']}")
    _pts = _ev.selection.points if _ev and getattr(_ev, "selection", None) else []
    if _pts and _pts[0].get("customdata") is not None:
        _c = _pts[0]["customdata"][0] if isinstance(_pts[0]["customdata"], list) else _pts[0]["customdata"]
        if S.get(f"lastclick_{S['season']}") != _c:
            S[f"lastclick_{S['season']}"] = _c
            S[f"trip_{S['season']}"] = _c
            S["p3tab"] = SUBS[NAV[2]][1]
st.markdown("<h1 class='ttl'>BMW i3 주행 조건별 에너지 소모</h1>", unsafe_allow_html=True)
st.markdown(f"<div class='subttl'>TUM 실주행 기록 · 학습 {seg_all['트립'].nunique()}트립, 1분 구간 {len(seg_all):,}개 "
            f"(겨울 {N_TRIPS['겨울']}트립 · 여름 {N_TRIPS['여름']}트립)</div>", unsafe_allow_html=True)
nl, nr = st.columns([3, 1])
sub = nl.segmented_control("하위 탭", SUBS[page], default=SUBS[page][0], required=True, key=SUBKEY[page], label_visibility="collapsed")
with nr.container(key="seasonbox"):
    st.markdown("<div class='sl'>계절</div>", unsafe_allow_html=True)
    season = st.segmented_control("계절", ["겨울", "여름"], default="겨울", required=True, key="season", label_visibility="collapsed")
st.markdown("<hr class='top'>", unsafe_allow_html=True)
tag = " (참고)" if season == "여름" else ""

# ======================================================================
# 1 전체 분석 (실제 데이터): 어떤 조건이 소모를 키우나
# ======================================================================
if page == NAV[0]:
    st.markdown("<div class='sec'>어떤 조건이 소모를 키우나</div>"
                "<div class='step'>실제 주행 기록(모델 아님) → 다음: 2 에너지 소비 예측</div>", unsafe_allow_html=True)
    seg = seg_all.copy()
    seg["시간h"] = np.where(seg["평균 속도(km/h)"] > 0.5, seg["이동 거리(km)"] / seg["평균 속도(km/h)"], 1 / 60)
    seg["냉난방Wh"] = seg["냉난방 전력(kW)"] * 1000 * seg["시간h"]
    tp = seg.groupby("트립").agg(계절=("계절", "first"), E=("실제 에너지(Wh)", "sum"), D=("이동 거리(km)", "sum"),
                                 H=("냉난방Wh", "sum")).reset_index()
    tp["소모율"] = tp["E"] / tp["D"]
    tp["비중"] = tp["H"] / tp["E"] * 100
    tp["거리"] = WH * 100 / tp["소모율"]
    tp["거리_끔"] = WH * 100 / (tp["소모율"] - tp["H"] / tp["D"])
    other = "여름" if season == "겨울" else "겨울"
    CA = T["조건평균"]
    avg = {s_: CA[(CA["계절"] == s_) & (CA["조건 종류"] == "전체")].iloc[0] for s_ in ["겨울", "여름"]}
    a_s, a_o = avg[season]["실제 평균 소모율(Wh/km)"], avg[other]["실제 평균 소모율(Wh/km)"]
    sh = {s_: tp[tp["계절"] == s_]["비중"].median() for s_ in ["겨울", "여름"]}
    k = st.columns(2)
    kpi(k[0], "평균 소모율 (실측)", f"{a_s:.0f}", "Wh/km",
        f"{other}({a_o:.0f})보다 1 km당 {abs(a_s / a_o - 1) * 100:.0f}% {'더 씀' if a_s > a_o else '덜 씀'} · {N_TRIPS[season]}트립{tag}")
    kpi(k[1], "냉난방이 쓴 에너지", f"{sh[season]:.1f}", "%",
        f"전체 소모 에너지 중 (트립 중앙값) · {other}({sh[other]:.1f}%)의 {sh[season] / sh[other]:.1f}배")
    st.write("")

    if sub == SUBS[page][0]:
        with st.container(border=True):
            box_title(st, "조건별 실제 평균 소모율 (Wh/km)", f"계절 평균 {a_s:.0f} Wh/km")
            fc = CA[(CA["계절"] == season) & (CA["조건 종류"] != "전체")]
            span = fc.groupby("조건 종류")["실제 평균 소모율(Wh/km)"].agg(lambda x: x.max() - x.min()).sort_values(ascending=False)
            vmax = fc["실제 평균 소모율(Wh/km)"].max() * 1.12
            ORDER = {"속도대": SPEEDS, "경사": ["내리막", "평지", "오르막"], "외기온": TEMPS[season],
                     "출발 구분": ["출발 후 5분 이내", "5분 이후"]}
            NAME = {"냉난방": "냉난방", "속도대": "속도", "경사": "경사", "외기온": "외기온", "출발 구분": "출발 후 시간"}
            html = ""
            for g in span.index:
                d = fc[fc["조건 종류"] == g].copy()
                if g in ORDER:
                    d["o"] = d["조건 값"].map({v: i for i, v in enumerate(ORDER[g])})
                else:
                    d["o"] = d["조건 값"].map(lambda v: LEVELS.index(v.split(" ")[0]) if v.split(" ")[0] in LEVELS else 9)
                d = d.sort_values("o")
                html += f"<div class='grp'>{NAME.get(g, g)} · 최대 차이 {span[g]:.0f} Wh/km</div>"
                items = []
                for _, r_ in d.iterrows():
                    v = r_["실제 평균 소모율(Wh/km)"]
                    nm = r_["조건 값"]
                    nm = TEMP_LABEL.get(nm, f"{SPEED_WORD[nm]} ({nm})" if nm in SPEED_WORD else nm)
                    if g == "냉난방":
                        nm = nm.replace(")", " kW)")
                    colr = "#d23c3c" if v > a_s * 1.08 else ("#8fb0de" if v < a_s * 0.95 else "#c9ccd4")
                    items.append((nm, v, colr, f"{int(r_['1분 구간수'])}구간 · {int(r_['트립수'])}트립"))
                html += bar_rows(items, vmax, a_s)
            st.markdown(html, unsafe_allow_html=True)
            st.markdown("<div class='foot'>빨강 = 계절 평균보다 8% 넘게 높음, 파랑 = 5% 넘게 낮음. 세로선 = 계절 평균.</div>", unsafe_allow_html=True)

    if sub == SUBS[page][1]:
        with st.container(border=True):
            cb = T["조합평균"]
            cb = cb[(cb["계절"] == season) & (cb["자료 부족"] == "아니오")].sort_values("실제 평균 소모율(Wh/km)", ascending=False)
            box_title(st, "소모율이 높은 조건 조합 순위", "실제 평균 Wh/km · 30구간·5트립 이상")
            vmax = cb["실제 평균 소모율(Wh/km)"].max() * 1.15
            html = ""
            for i, (_, r_) in enumerate(cb.iterrows(), 1):
                v = r_["실제 평균 소모율(Wh/km)"]
                colr = "#d23c3c" if v > a_s * 1.04 else ("#8fb0de" if v < a_s * 0.95 else "#c9ccd4")
                nm = (f"{TEMP_LABEL[r_['외기온 단계']]} · {SPEED_WORD[r_['속도대']]} · {r_['경사 단계']} · {HEAT[season]} {r_['냉난방'].split(' ')[0]}"
                      f" · {int(r_['1분 구간수'])}구간 {int(r_['트립수'])}트립")
                html += (f"<div class='rk'><div class='no'>{i}</div><div><div class='nm'>{md(nm)}</div>"
                         f"<div class='bk'><div class='bf' style='width:{v / vmax * 100:.1f}%;background:{colr}'></div>"
                         f"<div class='avg' style='left:{a_s / vmax * 100:.1f}%'></div></div></div><div class='vv'>{v:.0f}</div></div>")
            st.markdown(html, unsafe_allow_html=True)
            st.markdown(f"<div class='foot'>세로선 = {season} 평균 {a_s:.0f} Wh/km. 자료가 적은 조합(30구간·5트립 미만)은 뺐어요. 2 에너지 소비 예측 → '소모율 높은 조합에서 고르기'에서 이 조합으로 바로 예측할 수 있어요.</div>", unsafe_allow_html=True)

    if sub == SUBS[page][2]:
        st.write("")
        L2, R2 = st.columns(2, gap="medium")
        SC = {"여름": "#d9822b", "겨울": "#3b6fb6"}
        with L2.container(border=True):
            box_title(st, "트립별 전력 소모율 (Wh/km)", "두 계절 비교")
            fb = go.Figure()
            for s_ in ["여름", "겨울"]:
                t = tp[tp["계절"] == s_]
                fb.add_trace(go.Box(y=t["소모율"], name=f"{s_} (n={len(t)}트립)", marker_color=SC[s_], boxpoints="all", jitter=0.4,
                                    pointpos=0, text=t["트립"], hovertemplate="%{text}: %{y:.0f} Wh/km<extra></extra>"))
            layout(fb, 300, showlegend=False, yaxis_title="Wh/km", margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fb, width="stretch", config={"displayModeBar": False})
        with R2.container(border=True):
            box_title(st, "냉난방이 완충 주행거리에 주는 영향", "트립 중앙값 · 냉난방 0 가정")
            t5 = pd.DataFrame([{"계절": s_, "실제": tp[tp["계절"] == s_]["거리"].median(), "끔": tp[tp["계절"] == s_]["거리_끔"].median()}
                               for s_ in ["여름", "겨울"]])
            fr = go.Figure()
            fr.add_trace(go.Bar(x=t5["계절"], y=t5["실제"], name="실제 (냉난방 포함)", marker_color=[SC[x] for x in t5["계절"]],
                                text=[f"{v:.0f} km" for v in t5["실제"]], textposition="inside"))
            fr.add_trace(go.Bar(x=t5["계절"], y=t5["끔"] - t5["실제"], name="냉난방이 쓴 만큼", marker_color="#cfd6e0",
                                text=[f"+{d:.0f} km (+{(e / a - 1) * 100:.0f}%)" for d, e, a in zip(t5["끔"] - t5["실제"], t5["끔"], t5["실제"])],
                                textposition="outside", cliponaxis=False))
            layout(fr, 300, barmode="stack", yaxis_title="100% 충전 거리 (km)", margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fr, width="stretch", config={"displayModeBar": False})

# ======================================================================
# 2 에너지 소비 예측: ① 얼마나 쓰나 → ② 믿어도 되나
# ======================================================================
elif page == NAV[1]:
    st.markdown("<div class='sec'>이 조건으로 얼마나 쓰고 어디까지 가나</div>"
                "<div class='step'>① 이 조건이면 얼마나 쓰나 → ② 그 숫자를 믿어도 되나</div>", unsafe_allow_html=True)
    c = T["조건"]
    SUB = ["예측 결과", "소모율 높은 조합에서 고르기"]

    def pick(t_, sp_, sl_, lv_):   # 순위에서 고른 조합을 왼쪽 조건에 넣고 예측 결과로 이동
        S[f"temp_{season}"], S["speed"], S["slope"], S[f"lv_{season}_{t_}"] = t_, sp_, sl_, lv_
        S["p2tab"] = SUB[0]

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
        if sub == SUB[1]:
            with st.container(border=True):
                cb = T["조합평균"]
                cb = cb[(cb["계절"] == season) & (cb["자료 부족"] == "아니오")].sort_values("실제 평균 소모율(Wh/km)", ascending=False)
                a_s = T["조건평균"][(T["조건평균"]["계절"] == season) & (T["조건평균"]["조건 종류"] == "전체")].iloc[0]["실제 평균 소모율(Wh/km)"]
                box_title(st, f"{season} 소모율이 높은 조건 조합 순위", "실제 평균 Wh/km · 30구간·5트립 이상 · 고르면 그 조건으로 예측")
                vmax = cb["실제 평균 소모율(Wh/km)"].max() * 1.15
                for i, (_, r_) in enumerate(cb.iterrows(), 1):
                    v = r_["실제 평균 소모율(Wh/km)"]
                    lv_ = r_["냉난방"].split(" ")[0]
                    rr = cond_row(season, r_["외기온 단계"], r_["속도대"], r_["경사 단계"], lv_)
                    pr = rr["주행 소모율 일반(Wh/km)"] + rr["5분 이후 난방 전력(kW)"] * 1000 / rr["속도대 평균 속도(km/h)"]
                    colr = "#d23c3c" if v > a_s * 1.04 else ("#8fb0de" if v < a_s * 0.95 else "#c9ccd4")
                    nm = (f"{TEMP_LABEL[r_['외기온 단계']]} · {SPEED_WORD[r_['속도대']]} · {r_['경사 단계']} · {HEAT[season]} {lv_}"
                          f" · {int(r_['1분 구간수'])}구간 {int(r_['트립수'])}트립")
                    q1, q2 = st.columns([6, 1], vertical_alignment="center")
                    q1.markdown(f"<div class='rk'><div class='no'>{i}</div><div><div class='nm'>{md(nm)}</div>"
                                f"<div class='bk'><div class='bf' style='width:{v / vmax * 100:.1f}%;background:{colr}'></div>"
                                f"<div class='avg' style='left:{a_s / vmax * 100:.1f}%'></div></div></div>"
                                f"<div class='vv'>{v:.0f}<div class='sub' style='font-weight:400'>예측 {pr:.0f}</div></div></div>",
                                unsafe_allow_html=True)
                    q2.button("이 조건으로", key=f"pick_{season}_{i}", on_click=pick,
                              args=(r_["외기온 단계"], r_["속도대"], r_["경사 단계"], lv_), width="stretch")
                st.markdown(f"<div class='foot'>오른쪽 큰 숫자 = 실제 평균, 그 아래 = 같은 조건의 모델 예측(출발 5분 이후). 세로선 = {season} 평균 {a_s:.0f} Wh/km. "
                            "'이 조건으로'를 누르면 왼쪽 조건이 바뀌고 예측 결과로 넘어가요. 운행 거리·출발 잔량은 그대로예요.</div>",
                            unsafe_allow_html=True)
        else:
            msg = {"갈 수 있음": f"도착 후 {GREEN:.0f}% 이상 남음", "주의": f"도착 잔량 {RED:.0f}~{GREEN:.0f}%",
                   "충전 먼저": f"도착 잔량 {RED:.0f}% 미만"}[sig]
            st.markdown(f"<div class='banner' style='background:{sig_bg};color:{sig_c}'><b>{sig}</b>{msg}"
                        + (f" · 학습 자료가 적은 조건({n_seg}구간·{n_trip}트립)이라 참고값" if few else "") + f"{tag}</div>",
                        unsafe_allow_html=True)
            k = st.columns(4)
            kpi(k[0], "필요 에너지", f"{tot / 1000:.2f}", "kWh", f"배터리 {use_p:.1f}%p · 약 {minutes:.0f}분 운전")
            kpi(k[1], "도착 SoC", f"{arr_p:.1f}", "%", f"출발 {soc}%에서 {dist} km 뒤", sig_c)
            kpi(k[2], "갈 수 있는 최대 거리", f"{mx:.0f}", "km", f"잔량 {reserve}% 남김 · 0%까지 {mx0:.0f} km")
            if arr_p < reserve:
                kpi(k[3], "필요한 최소 출발 SoC", f"{need:.0f}", "%", f"지금보다 {need - soc:.0f}%p 더 충전" if need <= 100
                    else "100%로도 모자람 → 중간 충전", "#c0392b")
            else:
                kpi(k[3], "필요한 최소 출발 SoC", f"{need:.0f}", "%", f"현재 {soc}%로 충분")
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
            with st.container(border=True):
                box_title(st, "② 예측 근거", "출발 5분 제외 · 같은 계절 평지 기준 평균과 비교")
                a1, a2 = st.columns([3, 2], gap="large")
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
                lim = max(max(abs(v) for _, v in FAC), abs(tot_)) * 1.1 + 1
                items = [(n_, v, "#d9822b" if v > 0 else "#4f8a2a", f"{v:+.0f} ({v / base * 100:+.0f}%)")
                         for n_, v in sorted(FAC, key=lambda x: abs(x[1]), reverse=True)]
                items.append((f"합계 → 예측 {base + tot_:.0f}", tot_, BLUE, f"{tot_:+.0f} ({tot_ / base * 100:+.0f}%)"))
                a1.markdown(f"<div class='lab'>고른 조건이 {season} 기준 평균 {base:.0f} Wh/km를 바꾸는 정도 (Wh/km, 영향 큰 순)</div>"
                            + div_rows(items, lim), unsafe_allow_html=True)
                pf = T["성능"]
                m_ = pf[(pf["방법"] == PERF_MODEL) & (pf["계절"] == season)].iloc[0]
                b_ = pf[(pf["방법"] == PERF_BASE) & (pf["계절"] == season)].iloc[0]
                a2.markdown(f"<div class='lab'>실제 트립으로 검증한 신뢰도 ({season} {N_TRIPS[season]}트립, 처음 보는 트립)</div>"
                            f"<div class='big' style='margin-top:6px'>{m_['MAE']:.1f}<span class='unit'>Wh/km</span></div>"
                            f"<div class='sub'>1분 구간 평균 오차 (MAE) · 계절 평균만 쓸 때 {b_['MAE']:.1f}</div>"
                            f"<div class='big' style='margin-top:10px'>{m_['트립 MAPE']:.1f}<span class='unit'>%</span></div>"
                            f"<div class='sub'>트립 평균 오차율 (MAPE) · 계절 평균만 쓸 때 {b_['트립 MAPE']:.1f}%</div>",
                            unsafe_allow_html=True)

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

    if sub == SUBS[page][0]:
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
            st.markdown("<div class='foot'>위쪽 = 예측보다 많이 씀, 아래쪽 = 적게 씀(기록 확인 대상) · 트립 이름 순 · 점을 누르면 '선택한 트립 1분 흐름' 탭으로 넘어가요</div>",
                        unsafe_allow_html=True)

    if sub == SUBS[page][1]:
        st.markdown(f"<div class='step'>{trip}을 보고 있어요. 다른 트립은 '트립 관리도' 탭에서 점을 눌러 고르세요.</div>", unsafe_allow_html=True)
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
