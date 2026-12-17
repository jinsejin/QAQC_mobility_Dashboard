# BMW i3 에너지 소비 대시보드 (최종) — Streamlit 실행 파일
# 구조: common.py(설정·데이터·계산·도우미) + style.css(화면 모양) + views/(페이지 3개)
#   views/summary.py 1 전체 요약 · views/factors.py 2 요인 분석 · 에너지 예측 (+ views/simulate.py) · views/gaps.py 3 부족한 점 · views/design.py 4 추가 실험 설계 (계산은 analysis.py)
# 데이터: data/대시보드용/ CSV 10개만 읽음 (재학습·수정 없음). 모델 = 안전 방식("안전빵 모델"), SoC 1%p = 228 Wh
# 실행: .venv\Scripts\streamlit.exe run dashboard_final\app.py --server.port 8614 --theme.base light
import sys
from pathlib import Path

import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # common.py, views/ 를 찾도록

st.set_page_config(page_title="BMW i3 시제품 시험 분석", layout="wide", initial_sidebar_state="expanded")
st.markdown("<style>" + (HERE / "style.css").read_text(encoding="utf-8") + "</style>", unsafe_allow_html=True)

from common import ICON, N_TRIPS, NAV, S, go_page, init_state, seg_all  # noqa: E402
from views import design, factors, gaps, summary  # noqa: E402

init_state()

# ---- 사이드바: 페이지 메뉴 (접으면 아이콘만 남는 좁은 메뉴) ----
S.setdefault("mini", False)


def toggle_mini():
    S["mini"] = not S["mini"]


if S["mini"]:   # 좁은 메뉴: 폭을 줄이고 글자를 숨김 (아이콘에 마우스를 올리면 페이지 이름이 보임)
    st.markdown("<style>" + (HERE / "style_mini.css").read_text(encoding="utf-8") + "</style>", unsafe_allow_html=True)
sb = st.sidebar
with sb.container(key="sbhead", horizontal=True, vertical_alignment="center"):   # 제목과 접기 버튼을 한 줄에
    if not S["mini"]:
        st.markdown("<div class='sb-title'>BMW i3 시제품 시험 분석</div>", unsafe_allow_html=True, width="stretch")
    with st.container(key="mini_btn", width="content"):   # 글자는 CSS로 숨기고 아이콘만 보임
        st.button("메뉴 접기" if not S["mini"] else "메뉴 펼치기", key="mini_toggle", on_click=toggle_mini,
                  icon=":material/keyboard_double_arrow_left:" if not S["mini"] else ":material/keyboard_double_arrow_right:")
for p_, ic_ in zip(NAV, ICON):
    sb.button(p_, icon=ic_, key=f"nav_{p_}", type="primary" if S["pg"] == p_ else "secondary",
              on_click=go_page, args=(p_,), width="stretch", help=p_ if S["mini"] else None)
page = S["pg"]

# ---- 머리글: 제목 + 계절 선택(모든 페이지 공통) ----
nl, nr = st.columns([3, 1], vertical_alignment="center")
nl.markdown("<h1 class='ttl'>BMW i3 시제품 시험 분석 · 다음 시험 설계</h1>", unsafe_allow_html=True)
nl.markdown(f"<div class='subttl'>2019 시제품 실주행 시험 · 분석 {seg_all['트립'].nunique()}트립, 1분 구간 {len(seg_all):,}개 "
            f"(겨울 {N_TRIPS['겨울']}트립 · 여름 {N_TRIPS['여름']}트립)</div>", unsafe_allow_html=True)
with nr.container(key="seasonbox"):
    season = st.segmented_control("계절", ["겨울", "여름"], required=True, key="season", label_visibility="collapsed")
    n_seg_ = int((seg_all["계절"] == season).sum())   # 계절 버튼 바로 아래: 고른 계절의 트립·구간 수 (모든 페이지 공통, 2026-12-17)
    st.markdown(f"<div class='seasoncnt'>{season} · {N_TRIPS[season]}트립 · 1분 구간 {n_seg_}개</div>", unsafe_allow_html=True)
st.markdown("<hr class='top'>", unsafe_allow_html=True)
tag = " (참고)" if season == "여름" else ""

# ---- 페이지 그리기 ----
{NAV[0]: summary, NAV[1]: factors, NAV[2]: gaps, NAV[3]: design}[page].render(season, tag)
