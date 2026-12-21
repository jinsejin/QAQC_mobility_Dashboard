# 2 요인별 상세 분석 (2026-12-21 아티팩트 디자인)
# 보기 1 '요인별 영향 비교': 요인 탭 → 단계 카드(실측 평균 · 다른 요인을 맞춘 평균) · 요인 조합별 소모율 색 표 · 1분 구간 소모율 분포
# 보기 2 '조합 예측 · 민감도 분석' → views/simulate.py
import streamlit as st

import analysis as A
import ui
from common import S

MODES = ["요인별 영향 비교", "조합 예측 · 민감도 분석"]


def render(season, tag):
    S.setdefault("p2mode", MODES[0])
    if S["p2mode"] not in MODES:
        S["p2mode"] = MODES[0]
    with st.container(key="p2modes"):
        mode = st.segmented_control("보기", MODES, key="p2mode", required=True, label_visibility="collapsed")
    if mode == MODES[1]:
        from views import simulate
        simulate.render(season, tag)
        return

    S.setdefault("factor", ui.FACS[0])
    if S["factor"] not in ui.FACS:
        S["factor"] = ui.FACS[0]
    with st.container(key="factabs"):
        f = st.segmented_control("요인", ui.FACS, key="factor", required=True, label_visibility="collapsed")

    lv, mean = A.levels(season)
    t = lv[lv["요인"] == f].reset_index(drop=True)

    # ---- 단계 카드 ----
    cols = st.columns(len(t), gap="small")
    for c, (_, r) in zip(cols, t.iterrows()):
        pc = round(r["대비%"])
        pcol = "#b02a2a" if pc > 5 else ("#1f4e8a" if pc < -5 else "#5f6170")
        g = round(r["맞춘"]) - round(r["실측"])
        c.markdown(
            f"<div class='ax-lv' style='border-top:4px solid {ui.lvl_color(r['실측'], mean)}'>"
            f"<div class='nm'>{ui.name_of(f, r['단계'])}</div><div class='g2'>"
            f"<div><span class='l'>실측 평균</span><span class='v'>{r['실측']:.0f}<i> Wh/km</i></span>"
            f"<span class='s' style='color:{pcol}'>계절 평균 대비 {'+' if pc >= 0 else '−'}{abs(pc)}%</span></div>"
            f"<div><span class='l'>다른 요인을 맞춘 평균</span><span class='v' style='color:#4a4c58'>{r['맞춘']:.0f}<i> Wh/km</i></span>"
            f"<span class='s'>실측과 차이 {'+' if g > 0 else '−' if g < 0 else '±'}{abs(g)}</span></div></div>"
            f"<div class='ft'><span>학습 표본</span><span>{r['구간']}구간 · {r['트립']}트립</span></div></div>",
            unsafe_allow_html=True)

    # ---- 요인 조합별 소모율 (색 표) ----
    others = [o for o in ui.FACS if o != f]
    cx = A.cross2(season, f, others)
    with st.container(border=True, key="crossbox"):
        h = ("<div class='ax-h'>" + ui.h3("요인 조합별 소모율 (Wh/km)") +
             "<span class='ax-r'>계절 평균 대비 −80%<span class='ax-grad'></span>+80% 이상"
             "<span class='ax-dash'></span>30구간 미만</span></div>")
        h += "<div style='overflow-x:auto'><table class='ax-mx'><tr><th></th>"
        h += "<th class='sp'></th>".join(f"<th colspan='{len(A.order(season, o))}' class='gh'>{o}</th>" for o in others) + "</tr><tr><th></th>"
        h += "<th class='sp'></th>".join("".join(f"<th class='ch'>{ui.col_of(o, v)}</th>" for v in A.order(season, o)) for o in others) + "</tr>"
        for lvv in A.order(season, f):
            h += f"<tr><td class='rh'>{ui.name_of(f, lvv)}</td>"
            for gi, o in enumerate(others):
                if gi:
                    h += "<td class='sp'></td>"
                for v in A.order(season, o):
                    m, n, nt = cx[(lvv, o, v)]
                    if n == 0:
                        h += "<td><div class='c' style='background:#fbd9d9;color:#9b2222' title='자료 없음'><b>−</b><small>자료 없음</small></div></td>"
                        continue
                    bg, fg = ui.heat_color(m, mean, n < 30)
                    bd = "border:1px dashed #8a8d99" if n < 30 else "border:1px solid transparent"
                    tip = f"{ui.name_of(f, lvv)} × {ui.col_of(o, v)}: {m:.0f} Wh/km · {n}구간 · {nt}트립"
                    h += f"<td><div class='c' style='background:{bg};color:{fg};{bd}' title='{tip}'><b>{m:.0f}</b><small>{n}구간</small></div></td>"
            h += "</tr>"
        st.markdown(h + "</table></div>", unsafe_allow_html=True)

    # ---- 1분 구간 소모율 분포 ----
    with st.container(border=True, key="distbox"):
        qs = A.dist(season, f)
        d = A.seg()
        dd = d[d["계절"] == season]
        all_hi = max(dd.loc[dd[A.COL[o]] == v, "실제 소모율"].quantile(.9) for o in ui.FACS for v in A.order(season, o))
        q_lo = min(q[0] for _, q in qs)
        lo_ = -100 if q_lo < 0 else 0
        hi_ = 500 if all_hi > 400 else 400
        pos = lambda x: (min(max(x, lo_), hi_) - lo_) / (hi_ - lo_) * 100
        h = ("<div class='ax-h'>" + ui.h3(f"{f}에 따른 소모율 분포 (Wh/km)") +
             "<span class='ax-r'>막대 = 25~75% 구간 · 가는 선 = 10~90% · 점 = 중앙값 · 세로선 = 계절 평균</span></div>")
        for (_, q), (_, r) in zip(qs, t.iterrows()):
            col = "#f0a7a7" if r["실측"] > mean * 1.05 else ("#b9d0ee" if r["실측"] < mean * 0.95 else "#d6d9e0")
            h += (f"<div class='ax-bx'><span>{ui.name_of(f, r['단계'])}</span><div class='k'>"
                  f"<div class='wh' style='left:{pos(q[0]):.1f}%;width:{pos(q[4]) - pos(q[0]):.1f}%'></div>"
                  f"<div class='iq' style='left:{pos(q[1]):.1f}%;width:{pos(q[3]) - pos(q[1]):.1f}%;background:{col}'></div>"
                  f"<div class='md' style='left:{pos(q[2]):.1f}%'></div><div class='mn' style='left:{pos(mean):.1f}%'></div></div>"
                  f"<span class='v'>중앙값 <b>{q[2]:.0f}</b> · 25~75% <b>{q[1]:.0f}~{q[3]:.0f}</b></span></div>")
        ticks = [x for x in range(-100, 501, 100) if lo_ <= x <= hi_]
        h += ("<div class='ax-bx ax-ticks'><span></span><div class='k'>" +
              "".join(f"<span style='left:{pos(x):.1f}%'>{x}{'+' if x == hi_ and all_hi > hi_ else ''}</span>" for x in ticks) +
              "</div><span></span></div>")
        st.markdown(h, unsafe_allow_html=True)
