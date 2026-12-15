# BMW i3 에너지 소비 대시보드 (최종) — Streamlit 실행 파일
# 구조: common.py(설정·데이터·계산·도우미) + style.css(화면 모양) + views/(페이지 3개)
#   views/overview.py 1 전체 데이터 · views/predict.py 2 에너지 소비 예측 · views/monitor.py 3 이탈 모니터링
# 데이터: data/대시보드용/ CSV 10개만 읽음 (재학습·수정 없음). 모델 = 안전 방식("안전빵 모델"), SoC 1%p = 228 Wh
# 실행: .venv\Scripts\streamlit.exe run dashboard_final\app.py --server.port 8614 --theme.base light
import sys
from pathlib import Path

import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # common.py, views/ 를 찾도록

st.set_page_config(page_title="BMW i3 주행 조건별 에너지 소모", layout="wide", initial_sidebar_state="expanded")
st.markdown("<style>" + (HERE / "style.css").read_text(encoding="utf-8") + "</style>", unsafe_allow_html=True)

from common import ICON, N_TRIPS, NAV, S, go_page, init_state, seg_all  # noqa: E402
from views import monitor, overview, predict  # noqa: E402

init_state()

# ---- 사이드바: 페이지 메뉴 ----
sb = st.sidebar
sb.markdown("<div class='sb-title'>BMW i3 에너지 소모</div>", unsafe_allow_html=True)
for p_, ic_ in zip(NAV, ICON):
    sb.button(p_, icon=ic_, key=f"nav_{p_}", type="primary" if S["pg"] == p_ else "secondary",
              on_click=go_page, args=(p_,), width="stretch")
page = S["pg"]

if page == NAV[2]:
    monitor.handle_click()

# ---- 머리글: 제목 + 계절 선택(모든 페이지 공통) ----
nl, nr = st.columns([3, 1], vertical_alignment="center")
nl.markdown("<h1 class='ttl'>BMW i3 주행 조건별 에너지 소모</h1>", unsafe_allow_html=True)
nl.markdown(f"<div class='subttl'>TUM 실주행 기록 · 학습 {seg_all['트립'].nunique()}트립, 1분 구간 {len(seg_all):,}개 "
            f"(겨울 {N_TRIPS['겨울']}트립 · 여름 {N_TRIPS['여름']}트립)</div>", unsafe_allow_html=True)
with nr.container(key="seasonbox"):
    season = st.segmented_control("계절", ["겨울", "여름"], required=True, key="season", label_visibility="collapsed")
st.markdown("<hr class='top'>", unsafe_allow_html=True)
with st.container(key="topnav"):   # 사이드바를 접었을 때만 보이는 페이지 메뉴 (CSS로 표시/숨김)
    tn = st.columns(len(NAV) + 2, gap="small")
    for i_, (p_, ic_) in enumerate(zip(NAV, ICON)):
        tn[i_].button(p_, icon=ic_, key=f"top_{p_}", type="primary" if S["pg"] == p_ else "secondary",
                      on_click=go_page, args=(p_,), width="stretch")
tag = " (참고)" if season == "여름" else ""

# ---- 페이지 그리기 ----
{NAV[0]: overview, NAV[1]: predict, NAV[2]: monitor}[page].render(season, tag)
