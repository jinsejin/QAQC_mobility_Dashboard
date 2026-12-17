import re
# 공통: 설정값·데이터 읽기·계산 함수·화면 도우미·페이지 이동 콜백 (모든 페이지가 가져다 씀)
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

# ---------------- 설정 ----------------
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "대시보드용"
FILES = {
    "조건": "1_조건표.csv", "거리": "2_거리별_예측표.csv", "설정": "3_설정값.csv", "성능": "4_모델성능_비교.csv",
    "위험": "5_멈출위험_시뮬레이션.csv", "조건평균": "6_실제평균_조건별.csv", "조합평균": "7_실제평균_전체조합.csv",
    "출발평균": "8_실제평균_냉난방x출발.csv", "관리도": "9_관리도_트립별.csv", "구간": "10_구간_예측이탈_SoC.csv",
    "8단계": "11_8단계_소모율예측표.csv",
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
PERF_MODEL = "8단계 최종 모델"   # 1페이지 예측 오차 카드 = 8단계 최종 모델의 트립 MAPE (2026-12-16 사용자 결정)
PERF_BASE = "계절 평균 (기준선)"
RISK_MODEL = "안전 방식 (상위 90%)"
N_TRIPS = {"겨울": 36, "여름": 27}           # 학습·검증 트립 수
AXIS = "#555"   # 그래프 축 글자 색 (모든 그래프 공통)
UP, DOWN, BLUE, GREY = "#b5651d", "#4f8a2a", "#4a6fa5", "#9aa3ad"
JUDGE_COLOR = {"정상": BLUE, "주의": "#e0a100", "이상": "#c0392b"}
# 그래프 공통 색 테마 (3페이지 1분 흐름 기준): 보통 = 연파랑, 많이 씀 = 빨강, 적게 씀·음수 = 남색, 예측·기준선 = 검정, 보조 = 회색, SoC = 노랑
C_BASE, C_HIGH, C_LOW, C_LINE, C_GREY, C_WARN, C_BG = "#9fb4d6", "#d23c3c", "#4a6896", "#1f2430", "#c9ccd6", "#e0a100", "#fafafa"
C_HVAC = "#5e8c6a"   # 냉난방 선 = 톤 다운된 초록 (빨강 '많이 씀'과 헷갈리지 않게)


@st.cache_data
def load(files):   # 파일 목록을 인자로 받아서, 목록이 바뀌면 캐시도 새로 읽음 (배포 앱이 옛 캐시를 쓰지 않게)
    return {k: pd.read_csv(DATA / f, encoding="utf-8-sig") for k, f in files}


T = {k: v.copy() for k, v in load(tuple(FILES.items())).items()}
# 2페이지 예측 = 8단계 최종 모델 (계절별 Ridge + 속도대×냉난방 + 출발 5분, 2026-12-16 사용자 결정)
# 조건표 각 줄에 8단계 예측 소모율(냉난방 포함)을 붙여 둠
_c = T["조건"]
_c["냉난방 단계"] = [LEVEL_FULL[s_][l_] for s_, l_ in zip(_c["계절"], _c["5분 이후 난방"])]
T["조건"] = _c.merge(T["8단계"][["계절", "외기온 단계", "속도대", "경사 단계", "냉난방 단계", "예측 소모율(일반)", "예측 소모율(출발 직후 5분)",
                                 "학습 구간수", "학습 트립수"]].rename(columns={"학습 구간수": "조합 구간수", "학습 트립수": "조합 트립수"}),
                    on=["계절", "외기온 단계", "속도대", "경사 단계", "냉난방 단계"], how="left")
CFG = dict(zip(T["설정"]["항목"], T["설정"]["값"]))
WH = float(CFG["배터리 1%p당 에너지(Wh)"])           # 228
MARGIN = float(CFG["안전 여유 배수"])                  # 1.2
GREEN = float(CFG["신호등 초록 기준: 안전 도착 잔량(%) 이상"])   # 20
RED = float(CFG["신호등 빨강 기준: 안전 도착 잔량(%) 미만"])     # 10


def _bold(t):
    return re.sub(r"[*][*](.+?)[*][*]", r"<b>\1</b>", t)


def md(text):
    return text.replace("~", "&#126;")   # 마크다운 취소선 방지


def cond_row(season, temp, speed, slope, level):
    c = T["조건"]
    return c[(c["계절"] == season) & (c["외기온 단계"] == temp) & (c["속도대"] == speed) &
             (c["경사 단계"] == slope) & (c["5분 이후 난방"] == level)].iloc[0]


def energy(r, L):
    """8단계 최종 모델로 L km 총 에너지(Wh)를 구하고, 실측 평균 냉난방 전력으로 주행·출발 5분·이후 냉난방을 나눔.
    총 에너지 = 출발 5분 거리 × 예측 소모율(출발 직후 5분) + 나머지 거리 × 예측 소모율(일반)
    냉난방 = 출발 5분 평균 전력 × 달린 시간 + 5분 이후 단계 평균 전력 × 남은 시간, 주행 = 총 − 냉난방 (참고 분해)"""
    d = r["출발 5분 이동 거리(km)"]
    ds = min(L, d)
    v = r["속도대 평균 속도(km/h)"]
    total = ds * r["예측 소모율(출발 직후 5분)"] + (L - ds) * r["예측 소모율(일반)"]
    h5 = r["출발 5분 난방 전력 평균(kW)"] * 1000 * (5 / 60) * (ds / d)
    hl = r["5분 이후 난방 전력(kW)"] * 1000 * (L - ds) / v
    minutes = 5 * ds / d + (L - ds) / v * 60
    return total - h5 - hl, h5, hl, minutes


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
    ax = dict(showgrid=True, gridcolor="#f0f0f0", zeroline=False, color=AXIS,   # 모든 축 글자·눈금 같은 색
              tickfont=dict(color=AXIS), title_font=dict(color=AXIS))
    fig.update_layout(legend_font_color="#333")   # 테마가 바뀌어도 범례 글자색 고정
    fig.update_xaxes(**ax)
    fig.update_yaxes(**ax)
    return fig


def short(trip):
    return trip.replace("Trip", "")


# 관리도 판정 화면 이름: CSV의 "이상"은 고장으로 읽힐 수 있어 화면에서는 "크게 이탈"로 씀 (σ = 표준편차)
JUDGE_TXT = {"이상": "크게 이탈", "주의": "주의", "정상": "정상"}


def judge(j):
    return JUDGE_TXT.get(j, j)


def gap_text(v, dg=1):
    """예측 대비 실제 차이(%) → '예측보다 33.0% 적게 씀'"""
    return f"예측보다 {abs(v):.{dg}f}% {'많이' if v > 0 else '적게'} 씀"


HEAT = {"겨울": "히터", "여름": "에어컨"}
SPEED_WORD = {"30 미만": "정체", "30~60": "중속", "60 이상": "고속"}


S = st.session_state
NAV = ["1 기존 시험 결과 요약", "2 요인별 상세 분석", "3 데이터 한계 분석", "4 추가 시험 제안"]   # 2026-12-17 사용자 메뉴 이름
ICON = [":material/grid_view:", ":material/zoom_in:", ":material/monitoring:", ":material/science:"]
seg_all = T["구간"]


def init_state():   # 세션마다 처음 한 번: 첫 페이지·계절 기본값 (app.py가 매번 호출)
    if S.get("pg") not in NAV:   # 페이지 이름이 바뀌어도 옛 세션이 오류 나지 않게
        S["pg"] = NAV[0]
    S.setdefault("season", "겨울")


def go_page(p):
    S["pg"] = p


def pick(season_, t_, sp_, sl_, lv_):   # 1페이지 순위에서 고른 조합 → 2페이지 조건에 넣고 이동
    S[f"temp_{season_}"], S["speed"], S["slope"], S[f"lv_{season_}_{t_}"] = t_, sp_, sl_, lv_
    S["pg"] = NAV[1]


def go_trip(season_, trip_):   # 1페이지 이탈 알림에서 고른 트립 → 3페이지에서 그 트립 1분 흐름
    S[f"trip_{season_}"] = trip_
    S["pg"] = NAV[2]


# ---- 시험 설계 흐름: 1~3페이지에서 본 것 → 4페이지 다음 시험 추천 ----
FLOW = [("지난 시험 결과", "지난 시험에서 어떤 조건의 소비가 컸고, 그중 냉난방은 몇 %였나"),
        ("시험 전 소비 예측", "시험하기 전에 소비를 얼마로 가늠할 수 있고, 그 숫자를 믿을 수 있나"),
        ("확인할 시험 걸러내기", "환경(기온·속도·경사)으로 설명되지 않게 소모율이 다른 시험은 무엇인가"),
        ("다음 시험 추천", "그래서 다음에 무엇을 시험할까")]


def flow_header(i, step=""):
    """페이지 맨 위: 4단계 흐름 막대 + 이 페이지의 질문 (i = 0~3)"""
    cells = "".join(f"<div class='fl{' on' if k == i else ''}{' last' if k == 3 else ''}'><b>{k + 1}</b> {n}</div>"
                    for k, (n, _) in enumerate(FLOW))
    st.markdown(f"<div class='flow'>{cells}</div><div class='sec'>{FLOW[i][1]}?</div>"
                + (f"<div class='step'>{md(step)}</div>" if step else ""), unsafe_allow_html=True)


def handoff(i, items):
    """페이지 맨 아래: 이 페이지에서 4페이지(다음 시험 추천)로 넘어가는 것"""
    with st.container(key=f"handoff_{i}"):
        L, R = st.columns([5, 1.2], vertical_alignment="center")
        L.markdown("<div class='hof'><b>→ 다음 시험에 주는 것</b>"
                   + "".join("<div>· " + _bold(md(t)) + "</div>" for t in items) + "</div>", unsafe_allow_html=True)
        R.button("다음 시험 추천 보기", key=f"hof_btn_{i}", on_click=go_page, args=(NAV[3],), icon=":material/arrow_forward:", type="primary")
