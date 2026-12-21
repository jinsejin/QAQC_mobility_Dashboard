# 3 데이터 한계 분석 (2026-12-21 아티팩트 디자인)
# 탭 1 '표본 부족 조합': 숫자 카드 3개 · 요인 조합별 학습 표본 표(경사 → 속도 순 열) · 요인별 부족 정리
# 탭 2 '예측 이탈 트립': 숫자 카드 3개 · 관리도(점을 누르면 트립 선택) · 트립 머리줄 · 1분 단위 흐름(소모율 / 속도·냉난방 / 온도) · 원인 후보
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import analysis as A
import ui
from common import N_TRIPS, S, T, TEMP_LABEL, layout

TABS = ["표본 부족 조합", "예측 이탈 트립"]
SPS = {"30 미만": "30 km/h 미만", "30~60": "30~60 km/h", "60 이상": "60 km/h 이상"}


def render(season, tag):
    S.setdefault("gtab", TABS[0])
    if S["gtab"] not in TABS:
        S["gtab"] = TABS[0]
    with st.container(key="gtabs"):
        tab = st.segmented_control("보기", TABS, key="gtab", required=True, label_visibility="collapsed")
    if tab == TABS[0]:
        gap_tab(season)
    else:
        out_tab(season)


# ================= 표본 부족 조합 =================
def gap_tab(season):
    g = A.sample_grid(season)
    ok = g["충분"]
    flat = g[g["경사"] == "평지"]
    k = st.columns(3, gap="small")
    cards = [("표본이 부족한 조합 (기온·속도·경사)", f"{int((~ok).sum())}", f" / {len(g)}", "30구간 또는 5트립 미만"),
             ("학습 자료가 전혀 없는 칸 (냉난방까지)", f"{int(g['빈칸'].sum())}", f" / {len(g) * 3}", "기온·속도·경사·냉난방 4요인 조합 기준"),
             ("평지 조합의 최소 표본", f"{flat['구간'].min()}", "구간",
              f"평지 {len(flat)}개 조합은 {'모두 충분' if flat['충분'].all() else '일부 부족'} · 최소 트립 {flat['트립'].min()}개")]
    for c, (lab, big, unit, sub) in zip(k, cards):
        c.markdown(f"<div class='ax-kpi'><span class='l'>{lab}</span><span class='b'>{big}<span class='u'>{unit}</span></span>"
                   f"<span class='s'>{sub}</span></div>", unsafe_allow_html=True)

    with st.container(border=True, key="sgbox"):
        h = ("<div class='ax-h'>" + ui.h3("요인 조합별 학습 표본 (1분 구간 수 · 트립 수)") + "<span class='ax-r'>"
             + ui.legend_sq("#eef0f4", "충분 (30구간·5트립 이상)") + ui.legend_sq("#fff3d6", "부족 (10구간 이상)")
             + ui.legend_sq("#fbd09a", "매우 부족 (10구간 미만)") + ui.legend_sq("#fbd9d9", "자료 없음") + "</span></div>")
        sls, sps = ["평지", "내리막", "오르막"], A.order(season, "속도")
        h += "<div style='overflow-x:auto'><table class='ax-mx sg'><tr><th></th>"
        h += "<th class='sp'></th>".join(f"<th colspan='3' class='gh'>{s_}</th>" for s_ in sls) + "</tr><tr><th></th>"
        h += "<th class='sp'></th>".join("".join(f"<th class='ch'>{SPS[p]}</th>" for p in sps) for _ in sls) + "</tr>"
        for t_ in A.order(season, "출발 기온"):
            h += f"<tr><td class='rh'>{TEMP_LABEL[t_]}</td>"
            for gi, sl in enumerate(sls):
                if gi:
                    h += "<td class='sp'></td>"
                for p in sps:
                    r = g[(g["기온"] == t_) & (g["속도"] == p) & (g["경사"] == sl)].iloc[0]
                    none, deep = r["구간"] == 0, (not r["충분"]) and r["구간"] < 10
                    bg, fg = (("#fbd9d9", "#9b2222") if none else ("#eef0f4", "#262730") if r["충분"] else
                              ("#fbd09a", "#7a3d00") if deep else ("#fff3d6", "#7a5000"))
                    tip = f"{TEMP_LABEL[t_]} · {SPS[p]} · {sl}: {r['구간']}구간 · {r['트립']}트립"
                    h += f"<td><div class='c' style='background:{bg};color:{fg}' title='{tip}'><b style='font-size:15px'>{r['구간']}</b><small>{r['트립']}트립</small></div></td>"
            h += "</tr>"
        h += "</table></div><div class='ax-note'>숫자 = 1분 구간 수 · 아래 = 트립 수</div>"
        st.markdown(h, unsafe_allow_html=True)

    lack = g[~ok]
    flat_lack = (lack["경사"] == "평지").any()
    chip = lambda k_: {2: ("#fdecec", "#9b2222"), 1: ("#fff3d6", "#7a5000"), 0: ("#eef0f4", "#4a4c58")}[k_]
    rows = [("경사", 2, "부족 (주원인)", "기록된 주행 대부분이 평지라 내리막·오르막 조합에는 표본이 쌓이지 않음 · "
             + ("평지 조합도 일부 부족" if flat_lack else "평지 조합은 모두 충분")),
            ("냉난방", 1, "조합 시 부족", "냉난방만 보면 단계마다 충분하지만, 기온·속도·경사와 함께 나누면 많은 조합이 부족해짐"),
            ("속도", 1, "세분 필요", ("평지 조합에서도 일부 부족하고, " if flat_lack else "속도 때문에 생긴 부족은 없지만, ")
             + "60 km/h 이상 한 단계에 보통 속도와 고속이 함께 섞여 있어 속도 효과를 정확히 보기 어려움"),
            ("출발 기온",) + ((1, "일부 부족", "경사와 상관없이 평지 조합에서도 부족한 기온 단계가 있음") if flat_lack else
                            (0, "충분", "부족한 조합은 모두 경사 때문이고, 기온 자체로 생긴 부족은 없음"))]
    with st.container(border=True, key="lackbox"):
        h = "<div class='ax-h'>" + ui.h3("요인별 부족 정리") + "<span class='ax-r'>부족 = 30구간 또는 5트립 미만인 조합</span></div>"
        for f, k_, c_, t_ in rows:
            h += f"<div class='ax-lk'><b>{f}</b><span>{ui.chip(c_, *chip(k_))}</span><span>{t_}</span></div>"
        st.markdown(h, unsafe_allow_html=True)


# ================= 예측 이탈 트립 =================
def pick_from_chart(season):
    sel = S.get(f"cc_{season}")
    try:
        pts = sel["selection"]["points"]
    except (KeyError, TypeError):
        return
    if pts:
        cd = pts[0].get("customdata")
        S[f"trip_{season}"] = cd[0] if isinstance(cd, (list, tuple)) else cd


def out_tab(season):
    d = A.seg()
    ds = d[d["계절"] == season]
    mg = T["관리도"]
    mg = mg[mg["계절"] == season].reset_index(drop=True)
    n = len(mg)
    bad = mg[mg["판정"] != "정상"].assign(o=lambda x: (x["판정"] != "이상").astype(int)).sort_values("o")
    hi_e, soc = ds[ds["에너지 판정"] == "많이 씀"], ds[ds["SoC 판정"] == "빨리 줄어듦"]

    st.markdown("<h3 class='ax-t'>트립별 예측 대비 실제 소모</h3>", unsafe_allow_html=True)
    k = st.columns(3, gap="small")
    tags = "".join(ui.chip(f"{t.replace('Trip', '')} {j}", *ui.JT[j], "position:relative;top:-4px") for t, j in zip(bad["트립"], bad["판정"]))
    k[0].markdown(f"<div class='ax-kpi' style='{'border-left:4px solid #d33a3a' if len(bad) else ''}'><span class='l'>이탈 트립</span>"
                  f"<span class='bw' style='justify-content:flex-start;gap:6px 14px'><span class='b'>{len(bad)}<span class='u'> / {n}</span></span>{tags}</span>"
                  + ("" if len(bad) else "<span class='s'>모두 정상 범위</span>") + "</div>", unsafe_allow_html=True)
    k[1].markdown(f"<div class='ax-kpi'><span class='l'>에너지를 많이 쓴 1분 구간</span><span class='b'>{len(hi_e)}"
                  f"<span class='u'> / {len(ds)} · {len(hi_e) / len(ds) * 100:.1f}%</span></span></div>", unsafe_allow_html=True)
    if len(soc):
        allhi = (soc["속도대"] == "60 이상").all()
        whp = soc["실제 에너지(Wh)"].sum() / soc["SoC 감소(%p)"].sum()
        ds_ = ds[ds["SoC 감소(%p)"] > 0]
        whp_all = ds_["실제 에너지(Wh)"].sum() / ds_["SoC 감소(%p)"].sum()
        sub = f"1%p당 {whp:.0f} Wh({season} 평균 {whp_all:.0f})"
    else:
        allhi, sub = False, "해당 구간 없음"
    k[2].markdown(f"<div class='ax-kpi'><span class='l'>SoC가 빨리 줄어든 1분 구간</span><span class='b'>{len(soc)}"
                  f"<span class='u'>{' · 모두 60 km/h 이상' if allhi else ''}</span></span><span class='s'>{sub}</span></div>", unsafe_allow_html=True)

    # ---- 선택 트립 (기본 = 경계 근처가 아닌 첫 이탈 트립) ----
    first = mg[(mg["판정"] != "정상") & (mg["경계 근처"] != "예")]
    first = (first if len(first) else mg[mg["판정"] != "정상"] if len(bad) else mg)["트립"].iloc[0]
    key = f"trip_{season}"
    if S.get(key) not in set(mg["트립"]):
        S[key] = first
    trip = S[key]

    # ---- 관리도 ----
    c0, w_hi, w_lo, ucl, lcl = mg[["중심선", "경고상", "경고하", "UCL", "LCL"]].iloc[0]
    v = mg["차이(%)"]
    ytop, ybot = max(ucl, v.max()) + 5, min(lcl, v.min()) - 5
    with st.container(border=True, key="ccbox"):
        st.markdown("<div class='ax-h'>" + ui.h3("트립별 예측 대비 실제 소모 (%)") + "<span class='ax-r'>"
                    + ui.legend_sq("#a9acb8", "정상", True) + ui.legend_sq(ui.RED, "예측 ↑", True) + ui.legend_sq(ui.NAVY, "예측 ↓", True)
                    + "</span></div>", unsafe_allow_html=True)
        fig = go.Figure()
        fig.add_hrect(y0=w_hi, y1=ytop, fillcolor="rgba(211,58,58,0.07)", line_width=0)
        fig.add_hrect(y0=ybot, y1=w_lo, fillcolor="rgba(74,104,144,0.08)", line_width=0)
        for y_, col in [(c0, "#8a8d99"), (w_hi, "rgba(211,58,58,0.35)"), (w_lo, "rgba(74,104,144,0.35)"),
                        (ucl, "rgba(211,58,58,0.6)"), (lcl, "rgba(74,104,144,0.6)")]:
            fig.add_hline(y=y_, line=dict(color=col, width=1, dash="solid" if y_ == c0 else "dash"))
        cols, sizes, lcols, lws, fills = [], [], [], [], []
        for _, r in mg.iterrows():
            base = "#a9acb8" if r["판정"] == "정상" else (ui.RED if r["차이(%)"] > 0 else ui.NAVY)
            sel = r["트립"] == trip
            sz = (15 if r["판정"] == "이상" else 12) + (4 if sel else 0)
            if r["판정"] == "주의":
                fills.append("#ffffff"); lcols.append("#a51f1f" if r["차이(%)"] > 0 else ui.NAVY); lws.append(3)
            else:
                fills.append(base); lcols.append("#262730" if sel else "#ffffff"); lws.append(3 if sel else (2 if r["판정"] == "이상" else 0))
            sizes.append(sz)
        x = list(range(n))
        fig.add_scatter(x=x, y=v, mode="markers", customdata=mg[["트립"]].to_numpy(),
                        marker=dict(size=sizes, color=fills, line=dict(color=lcols, width=lws)),
                        text=[f"{t} {d_:+.1f}% · {j}" for t, d_, j in zip(mg["트립"], v, mg["판정"])],
                        hovertemplate="%{text}<extra></extra>", selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)))
        lab = mg[(mg["판정"] != "정상") | (mg["트립"] == trip)]
        for i, r in lab.iterrows():
            fig.add_annotation(x=i, y=r["차이(%)"], text=f"{r['트립'].replace('Trip', '')} {r['차이(%)']:+.1f}%", showarrow=False,
                               xanchor="right" if i > n * 0.85 else "left", xshift=-12 if i > n * 0.85 else 12, font=dict(size=11, color="#262730"))
        layout(fig, 230, margin=dict(l=10, r=10, t=6, b=6), showlegend=False, plot_bgcolor="#fbfbfc")
        fig.update_xaxes(visible=False, range=[-1, n])
        fig.update_yaxes(range=[ybot, ytop], tickvals=[lcl, w_lo, c0, w_hi, ucl], ticktext=["−3σ", "−2σ", "평균", "+2σ", "+3σ"], showgrid=False)
        st.plotly_chart(fig, width="stretch", key=f"cc_{season}", on_select=lambda: pick_from_chart(season), selection_mode="points",
                        config={"displayModeBar": False})
        st.markdown("<div class='ax-note'>판정 기준: 평균 ±2σ 초과 = 주의 / ±3σ 초과 = 이상 (σ = 표준편차) · 점을 누르면 아래에 그 트립을 보여 줌</div>",
                    unsafe_allow_html=True)

    # ---- 트립 머리줄 ----
    r = mg.set_index("트립").loc[trip]
    tg = ds[ds["트립"] == trip].sort_values("구간번호")
    n_hi, n_soc = int((tg["에너지 판정"] == "많이 씀").sum()), int((tg["SoC 판정"] == "빨리 줄어듦").sum())
    cs = A.art_causes(trip)
    flagged = r["판정"] != "정상" and r["경계 근처"] != "예"
    dv = r["차이(%)"]
    judge = f"{r['판정']}{' · 경계 근처' if r['경계 근처'] == '예' else ''} · 예측 {'↑' if dv > 0 else '↓'} {abs(dv):.1f}%"
    with st.container(border=True, key="tdhead"):
        L, R = st.columns([5, 1.3], vertical_alignment="center")
        cls = ""
        if r["판정"] != "정상":
            cls = ui.chip("환경 요인으로 설명됨", "#e8f0fb", "#1f4e8a", "font-size:13px;border-radius:6px") if cs else \
                ui.chip("기록된 요인으로 설명 안 됨", "#f3e8fb", "#5b2a86", "font-size:13px;border-radius:6px")
        cnt = lambda c_, t_, n_: (f"<span class='ax-fl'><span class='sq2' style='background:{c_}'></span>{t_} <b>{n_} / {len(tg)}</b></span>")
        L.markdown(f"<div class='ax-th'><span class='nm'>{trip}</span>{ui.chip(judge, *ui.JT[r['판정']])}{cls}"
                   f"<span>실제 {r['실제(Wh/km)']:.0f} / 예측 {r['예측(Wh/km)']:.0f} Wh/km</span>"
                   + cnt(ui.RED, "에너지 많이 쓴 구간", n_hi) + cnt("#e0a100", "SoC 빨리 줄어든 구간", n_soc) + "</div>", unsafe_allow_html=True)
        R.selectbox("트립 선택", list(mg["트립"]), key=key, label_visibility="collapsed",
                    format_func=lambda t: t + ("" if mg.set_index("트립").loc[t, "판정"] == "정상" else " · " + mg.set_index("트립").loc[t, "판정"]))

    # ---- 1분 단위 흐름 + 원인 후보 ----
    L, R = st.columns([2.2, 1], gap="medium")
    with L.container(border=True, key="flowbox"):
        st.markdown("<div class='ax-h'>" + ui.h3("트립 진행에 따른 변화 (1분 단위)") + "</div>", unsafe_allow_html=True)
        tp = A.minute_temps()
        tt = tp[tp["트립"] == trip].set_index("구간번호").reindex(tg["구간번호"]) if tp is not None else None
        fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.09, row_heights=[0.48, 0.28, 0.24],
                            specs=[[{}], [{"secondary_y": True}], [{}]],
                            subplot_titles=("소모율 (Wh/km) · 막대 = 실제, 선 = 예측", "속도 (km/h, 회색 막대) · 냉난방 (kW, 파란 선)", "온도 (°C) · 배터리 · 실내 · 외기(점선)"))
        col = [ui.RED if e == "많이 씀" else ("#e0a100" if s_ == "빨리 줄어듦" else "#c9ccd6") for e, s_ in zip(tg["에너지 판정"], tg["SoC 판정"])]
        fmin = max(-250, (tg["실제 소모율"].min() // 50) * 50) if tg["실제 소모율"].min() < 0 else 0
        fig.add_bar(x=tg["구간번호"], y=tg["실제 소모율"].clip(lower=fmin, upper=500), marker_color=col, row=1, col=1,
                    customdata=tg["실제 소모율"], hovertemplate="%{x}분 · 실제 %{customdata:.0f} Wh/km<extra></extra>")
        fig.add_scatter(x=tg["구간번호"], y=tg["교차검증 예측 소모율"], mode="lines", line=dict(color="#262730", width=2), row=1, col=1,
                        hovertemplate="예측 %{y:.0f} Wh/km<extra></extra>")
        fig.add_bar(x=tg["구간번호"], y=tg["평균 속도(km/h)"], marker_color="#c9ccd6", row=2, col=1, hovertemplate="%{y:.0f} km/h<extra></extra>")
        fig.add_scatter(x=tg["구간번호"], y=tg["냉난방 전력(kW)"], mode="lines", line=dict(color=ui.BLUE, width=2.5), row=2, col=1,
                        secondary_y=True, hovertemplate="냉난방 %{y:.2f} kW<extra></extra>")
        if tt is not None:
            for c_, nm, cl, dash, w in [("외기(°C)", "외기", "#8a8d99", "dash", 1.5), ("실내(°C)", "실내", "#2a9d8f", "solid", 2),
                                        ("배터리(°C)", "배터리", "#c26a00", "solid", 2.5)]:
                fig.add_scatter(x=tg["구간번호"], y=tt[c_], mode="lines", line=dict(color=cl, width=w, dash=dash), row=3, col=1,
                                hovertemplate=f"{nm} %{{y:.1f}}°C<extra></extra>")
        layout(fig, 560, showlegend=False, bargap=0.28, plot_bgcolor="#fbfbfc", margin=dict(l=10, r=10, t=26, b=10))
        fig.update_xaxes(ticksuffix="분", showgrid=False)
        fig.update_yaxes(range=[fmin, 500], row=1, col=1)
        fig.update_yaxes(range=[0, 140], dtick=70, row=2, col=1, secondary_y=False)
        fig.update_yaxes(range=[0, 6], dtick=3, row=2, col=1, secondary_y=True, showgrid=False)
        fig.update_annotations(font_size=12, font_color="#262730", x=0, xanchor="left")
        st.plotly_chart(fig, width="stretch", key=f"flow_{trip}", config={"displayModeBar": False})
        st.markdown(f"<div class='ax-note'>가로축 = 출발 후 경과 시간 (세 그래프 공통) · {'−250 아래와 500 위는' if fmin <= -250 else '500 위는'} 잘라 표시</div>",
                    unsafe_allow_html=True)

    with R.container(border=True, key="causebox"):
        rows = A.cause_rows(trip)
        h = ("<div class='ax-h'>" + ui.h3("원인 후보" if flagged else "요인 비교") + "</div>"
             "<div class='ax-ct'><div class='hd'><span>요인</span><span>트립</span><span>계절 평균</span></div>")
        for x in rows:
            red = abs(x["z"]) >= 1.5
            h += f"<div class='rw'><span>{x['이름']}</span><span style='{'color:#b02a2a;font-weight:700' if red else ''}'>{x['값']}</span><span>{x['평균']}</span></div>"
        h += ("</div><div class='ax-note' style='line-height:1.6'>빨간 값 = 계절 평균에서 1.5 표준편차 이상 벗어난 요인 · "
              "하나라도 있으면 \"환경 요인으로 설명됨\"</div>")
        st.markdown(h, unsafe_allow_html=True)


def topics(season):   # 예전 4페이지가 쓰던 함수 (지금 4페이지는 쓰지 않음)
    return None
