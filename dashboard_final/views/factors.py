# 2 요인 분석 · 에너지 예측 (요인 분석 탭): 요인 하나를 고르면 단계별 실측·조건을 맞춘 평균, 다른 요인과의 교차표, 1분 분포, 상호작용
import streamlit as st

import analysis as A
from common import C_HIGH, S, box_title

BLUE_BG, RED_BG, GREY_BG = "#dbe6f6", "#f6cccc", "#eceef2"


def badge(r):
    if r["기준"]:
        return "<span class='bdg b0'>비교 기준</span>"
    if r["일치"] and abs(r["효과"]) >= 5:
        return "<span class='bdg b1'>데이터로 확인됨</span>"
    return "<span class='bdg b2'>방향 불확실</span>"


def render(season, tag):
    lv, avg = A.levels(season)
    S.setdefault("factor", A.FACTORS[0])
    if S["factor"] not in A.FACTORS:
        S["factor"] = A.FACTORS[0]
    MODES = ["요인 분석", "에너지 예측"]
    S.setdefault("p2mode", MODES[0])
    st.markdown(f"<div class='pgh'><span class='pgt'>요인 분석 · 에너지 예측</span>"
                f"<span class='pgr'>{season} · 요인 분석 = 지난 시험에서 요인별 영향 확인 · 에너지 예측 = 조건을 넣어 필요 에너지 계산</span></div>",
                unsafe_allow_html=True)
    mode = st.segmented_control("보기", MODES, key="p2mode", required=True, label_visibility="collapsed",
                                format_func=lambda m: {"요인 분석": "요인 분석 · 단계별 결과", "에너지 예측": "에너지 예측 · 조건 직접 설정"}[m])
    if mode == "에너지 예측":
        from views import simulate
        simulate.render(season, tag)
        return
    with st.container(key="factorrow", horizontal=True, vertical_alignment="center"):   # 하위 선택: 이름표 + 작은 알약 버튼
        st.markdown("<span class='fsl'>요인 선택</span>", unsafe_allow_html=True, width="content")
        f = st.segmented_control("요인", A.FACTORS, key="factor", required=True, label_visibility="collapsed")
    t = lv[lv["요인"] == f].reset_index(drop=True)
    rk = A.ranking(season).set_index("요인").loc[f]
    inter = A.interactions(season)

    # ---- 요약 띠 ----
    lo, hi = t.loc[t["맞춘"].idxmin()], t.loc[t["맞춘"].idxmax()]
    extra = ""
    if f in ("냉난방", "속도"):
        big = max(inter, key=lambda x: abs(x[1]))
        extra = f" {big[0]}이 겹치면 {big[1]:+.0f} Wh/km가 더해짐."
    st.markdown(f"<div class='fbn'><div class='fbt'>{season} · {f} ({len(t)}단계)</div>"
                f"<div>조건을 맞추면 {lo['이름']} {lo['맞춘']:.0f} → {hi['이름']} {hi['맞춘']:.0f} Wh/km로 최대 {rk['차이']:.0f} 차이 "
                f"(단순 비교 {rk['단순']:.0f}).{extra}</div></div>", unsafe_allow_html=True)

    # ---- 단계 카드 ----
    cols = st.columns(len(t))
    for c, (_, r) in zip(cols, t.iterrows()):
        top = "#7aa0d8" if r["기준"] else (C_HIGH if (r["효과"] > 5 and r["일치"]) else ("#7aa0d8" if (r["효과"] < -5 and r["일치"]) else "#c9ccd6"))
        eff = "기준 (0)" if r["기준"] else (("±0" if abs(r["효과"]) < 0.5 else f"{r['효과']:+.0f}") + " Wh/km" + ("" if r["일치"] else " · 방향 불확실"))
        c.markdown(f"<div class='lvc' style='border-top:4px solid {top}'><div class='lvh'><b>{r['이름']}</b>{badge(r)}</div>"
                   f"<div class='lvg'><div><div class='l'>실측 평균</div><div class='v'>{r['실측']:.0f}<span>Wh/km</span></div>"
                   f"<div class='s' style='color:{C_HIGH if r['대비%'] > 5 else '#555'}'>계절 평균 대비 {r['대비%']:+.0f}%</div></div>"
                   f"<div><div class='l'>조건을 맞춘 평균</div><div class='v'>{r['맞춘']:.0f}<span>Wh/km</span></div><div class='s'>다른 요인 구성을 계절 전체와 같게 맞춤</div></div></div>"
                   f"<div class='lvt'><div><span>모델 효과 (다른 조건 고정)</span><b>{eff}</b></div>"
                   f"<div><span>학습 표본</span><span>{r['구간']}구간 · {r['트립']}트립</span></div>"
                   f"<div><span>평균 속도 · {A.HEAT_W[season]} · 외기온</span><span>{r['속도']:.0f} km/h · {r['냉난방kW']:.2f} kW · {r['외기온']:.1f}°C</span></div></div></div>",
                   unsafe_allow_html=True)

    # ---- 다른 요인과 함께 볼 때 ----
    with st.container(border=True, key="crossbox"):
        box_title(st, "다른 요인과 함께 볼 때 (실측 평균 Wh/km)",
                  f"<span class='sq' style='background:{RED_BG}'></span>계절 평균 대비 +5% 초과 <span class='sq' style='background:{GREY_BG}'></span>±5% 이내 "
                  f"<span class='sq' style='background:{BLUE_BG}'></span>−5% 미만 <span class='sq hat'></span>30구간 미만")
        groups = A.cross(season, f)
        names = [r["이름"] for _, r in t.iterrows()]
        h = "<table class='xt'><tr><th></th>" + "".join(f"<th colspan='{len(cols_)}' class='gh'>{o}</th>" for o, cols_ in groups) + "</tr>"
        h += "<tr><th></th>" + "".join(f"<th class='sh'>{nm}</th>" for _, cols_ in groups for nm, _ in cols_) + "</tr>"
        for i, nm in enumerate(names):
            h += f"<tr><td class='rh'>{nm}</td>"
            for _, cols_ in groups:
                for _, cells in cols_:
                    v, n, _tr = cells[i]
                    if n == 0:
                        h += "<td><div class='xc' style='background:#fff;border:1px dashed #ddd'>–<small>0구간</small></div></td>"
                        continue
                    bg = RED_BG if v > avg * 1.05 else (BLUE_BG if v < avg * 0.95 else GREY_BG)
                    h += f"<td><div class='xc{' hat' if n < 30 else ''}' style='background-color:{bg}'>{v:.0f}<small>{n}구간</small></div></td>"
            h += "</tr>"
        h += "</table><div class='foot'>행 = 이 요인의 단계 · 열 = 다른 요인의 단계 · 칸 아래 숫자 = 1분 구간 수</div>"
        st.markdown(h, unsafe_allow_html=True)

    # ---- 분포 + 상호작용 ----
    L, R = st.columns([2.2, 1])
    with L.container(border=True, key="distbox"):
        box_title(st, "단계별 1분 구간 소모율 분포 (Wh/km)", "막대 = 25~75% 구간 · 가는 선 = 10~90% · 점 = 중앙값 · 세로선 = 계절 평균")
        lo_, hi_ = -100, 500
        pos = lambda x: (min(max(x, lo_), hi_) - lo_) / (hi_ - lo_) * 100
        h = ""
        for (nm, q), (_, r) in zip(A.dist(season, f), t.iterrows()):
            col = C_HIGH if r["대비%"] > 5 else ("#9fb9e2" if r["대비%"] < -5 else "#c9ccd6")
            h += (f"<div class='dsr'><div class='dsn'>{nm}</div><div class='dsk'>"
                  f"<div class='wh' style='left:{pos(q[0]):.1f}%;width:{pos(q[4]) - pos(q[0]):.1f}%'></div>"
                  f"<div class='bx' style='left:{pos(q[1]):.1f}%;width:{pos(q[3]) - pos(q[1]):.1f}%;background:{col}'></div>"
                  f"<div class='md' style='left:{pos(q[2]):.1f}%'></div><div class='av' style='left:{pos(avg):.1f}%'></div></div>"
                  f"<div class='dsv'>중앙값 {q[2]:.0f} · 25~75% {q[1]:.0f}~{q[3]:.0f}</div></div>")
        h += "<div class='dsr' style='margin-top:0'><div></div><div class='dsa'>" + "".join(f"<span style='left:{pos(x):.1f}%'>{x}{'+' if x == hi_ else ''}</span>" for x in range(lo_, hi_ + 1, 100)) + "</div><div></div></div>"
        st.markdown(h, unsafe_allow_html=True)
    with R.container(border=True, key="interbox"):
        box_title(st, "겹칠 때 커지는 효과 (모델 상호작용)")
        if f in ("냉난방", "속도"):
            h = "".join(f"<div class='itr'><span>{nm}</span><b style='color:{C_HIGH if v > 0 else '#2f5a9e'}'>{v:+.0f}</b>"
                        f"<span class='s'>{'5묶음 일치' if ok else '부호 엇갈림'}</span></div>" for nm, v, ok in inter)
            h += "<div class='foot'>기본 효과에 더해지는 값 (Wh/km) · 교차검증 5묶음 부호 일치 여부</div>"
        else:
            h = "<div class='foot' style='margin-top:6px'>모델의 상호작용 항은 속도대 × 냉난방만 넣었음 (CLAUDE.md 규칙). 이 요인은 다른 요인과 더해지는 효과로만 봄 → 위 교차표에서 겹친 칸의 실측을 확인.</div>"
        st.markdown(h, unsafe_allow_html=True)
