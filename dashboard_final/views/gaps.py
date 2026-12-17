# 3 데이터 한계 분석: ① 표본이 부족한 조건 ② 예측 이탈이 환경 요인으로 설명되는가 ③ 이탈 트립 상세 (+ topics(): 4페이지에서 쓰는 이후 시험 주제)
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import analysis as A
from common import C_HIGH, C_HVAC, N_TRIPS, NAV, S, T, TEMP_LABEL, box_title, gap_text, judge, layout, short

YEL, GREY, NAVY = "#e0a100", "#c8cbd6", "#4a6896"


def chip(r):
    cls = "cr" if r["판정"] == "이상" else "cy"
    return f"<span class='chip {cls}'>{judge(r['판정'])} · {gap_text(r['차이(%)'])}</span>"


def go_design(i):
    S["pg"] = NAV[3]


@st.cache_data
def extra(season, _v=2):
    p = A.EXTRA
    if not p.exists():
        return None
    e = pd.read_csv(p, encoding="utf-8-sig")
    w = e[(e["계절"] == season) & e["트립"].isin(A.seg()["트립"].unique())]
    sec = w["정차 시간(초)"].sum()
    return {"n": len(w), "정차비중": sec / (w["운행 시간(분)"].sum() * 60) * 100,
            "에너지비중": w["정차 에너지(Wh)"].sum() / w["전체 에너지(Wh)"].sum() * 100,
            "냉난방비중": w["정차 냉난방(Wh)"].sum() / w["정차 에너지(Wh)"].sum() * 100,
            "전력": w["정차 에너지(Wh)"].sum() / (sec / 3600) / 1000, "히터": w["정차 히터(Wh)"].sum() / (sec / 3600) / 1000}


def render(season, tag):
    d = A.seg()
    ds = d[d["계절"] == season]
    st.markdown(f"<div class='pgh'><span class='pgt'>데이터 한계 분석: 표본 부족과 예측 이탈</span></div>", unsafe_allow_html=True)

    mg = T["관리도"]
    mg = mg[mg["계절"] == season].reset_index(drop=True)
    TABS = ["표본 부족 조건", "예측 이탈 트립"]
    S.setdefault("gtab", TABS[0])
    if S["gtab"] not in TABS:   # 옮겨 간 탭을 고른 채로 남은 세션 대비
        S["gtab"] = TABS[0]
    tab = st.segmented_control("데이터 한계", TABS, key="gtab", required=True, label_visibility="collapsed")
    if tab == TABS[0]:
        # ================= ① 표본 부족 =================
        g = A.sample_grid(season)
        lack = g[~g["충분"]]
        slope = g[g["경사"] != "평지"]
        flat = g[g["경사"] == "평지"]
        full = ds.groupby(["외기온 단계", "속도대", "경사 단계", "냉난방 단계"]).size()
        empty81 = 81 - len(full)
        k = st.columns(3)
        k[0].markdown(f"<div class='kpi2'><div class='lab'>표본이 부족한 조합 (기온·속도·경사)</div><div class='big'>{len(lack)}<span class='unit'>/ {len(g)}</span></div>"
                      f"<div class='sub'>{A.N_HI}구간 또는 {A.T_HI}트립 미만 · 경사가 있는 조합 {int((~slope['충분']).sum())}/{len(slope)}</div></div>", unsafe_allow_html=True)
        k[1].markdown(f"<div class='kpi2'><div class='lab'>학습 자료가 전혀 없는 칸 (냉난방까지)</div><div class='big'>{empty81}<span class='unit'>/ 81</span></div>"
                      f"<div class='sub'>기온·속도·경사·냉난방 4요인 조합 기준</div></div>", unsafe_allow_html=True)
        k[2].markdown(f"<div class='kpi2'><div class='lab'>평지 조합의 최소 표본</div><div class='big'>{flat['구간'].min()}<span class='unit'>구간</span></div>"
                      f"<div class='sub'>평지 {len(flat)}개 조합은 {'모두 충분' if flat['충분'].all() else str(int((~flat['충분']).sum())) + '개 부족'} · 최소 트립 {flat['트립'].min()}개</div></div>",
                      unsafe_allow_html=True)
        with st.container(border=True, key="sgbox"):
            box_title(st, "조건 조합별 학습 표본 (1분 구간 수 · 트립 수)",
                      "<span class='sq' style='background:#eceef2'></span>충분 (30구간·5트립 이상) <span class='sq' style='background:#fdefc6'></span>부족 "
                      "<span class='sq' style='background:#f8d4d4'></span>자료 없음")
            sps, sls = A.order(season, "속도"), A.order(season, "경사")
            h = "<table class='sg'><tr><th></th>" + "".join(f"<th colspan='3' class='gh'>{A.label(season, '속도', s_, False)} ({s_})</th>" for s_ in sps) + "</tr>"
            h += "<tr><th></th>" + "".join(f"<th class='sh'>{s_}</th>" for _ in sps for s_ in sls) + "</tr>"
            for t_ in A.order(season, "출발 기온"):
                h += f"<tr><td class='rh'>{TEMP_LABEL[t_]}</td>"
                for s_ in sps:
                    for l_ in sls:
                        r = g[(g["기온"] == t_) & (g["속도"] == s_) & (g["경사"] == l_)].iloc[0]
                        bg = "#f8d4d4" if r["구간"] == 0 else ("#eceef2" if r["충분"] else "#fdefc6")
                        sub = f"{r['트립']}트립" + (f" · 빈 칸 {r['빈칸']}" if r["빈칸"] else "")
                        h += f"<td><div class='sgc' style='background:{bg}'><b>{r['구간']}</b><small>{sub}</small></div></td>"
                h += "</tr>"
            h += "</table><div class='foot'>셀 숫자 = 학습에 쓴 1분 구간 수 · 아래 = 트립 수와 냉난방 3단계 중 자료가 없는 칸 수 · 경사는 고도 센서 오차를 고려해 ±0.7%로 구분</div>"
            st.markdown(h, unsafe_allow_html=True)

        # ---- 표본이 부족한 조합 목록 (위 격자에서 노란·빨간 칸만, 모자란 정도가 큰 순) ----
        hv_lv = A.LV[season]["냉난방 단계"]
        lst = lack.copy()
        lst["구간부족"] = (A.N_HI - lst["구간"]).clip(lower=0)
        lst["트립부족"] = (A.T_HI - lst["트립"]).clip(lower=0)
        lst = lst.sort_values(["구간", "트립"]).reset_index(drop=True)
        with st.container(border=True, key="lackbox"):
            box_title(st, f"표본이 부족한 조합 {len(lst)}개 (모자란 정도가 큰 순)",
                      f"기준 = {A.N_HI}구간 · {A.T_HI}트립 이상 · 냉난방 빈 단계 = 그 조합에서 자료가 하나도 없는 냉난방 단계")
            h = ("<table class='ot lk'><tr><th>#</th><th>출발 기온</th><th>속도</th><th>경사</th><th>1분 구간</th><th>트립</th>"
                 "<th>부족한 것</th><th>냉난방 빈 단계</th></tr>")
            for i, r in lst.iterrows():
                g_ = ds[(ds["외기온 단계"] == r["기온"]) & (ds["속도대"] == r["속도"]) & (ds["경사 단계"] == r["경사"])]
                empty = [A.label(season, "냉난방", lv_, False).split(" ")[-1] for lv_ in hv_lv if (g_["냉난방 단계"] == lv_).sum() == 0]
                need = []
                if r["구간부족"] > 0:
                    need.append(f"구간 {int(r['구간부족'])}개 더")
                if r["트립부족"] > 0:
                    need.append(f"트립 {int(r['트립부족'])}개 더")
                zero = r["구간"] == 0
                h += (f"<tr><td>{i + 1}</td><td>{TEMP_LABEL[r['기온']]}</td><td>{A.label(season, '속도', r['속도'])}</td><td>{r['경사']}</td>"
                      f"<td><b style='color:{'#b3261e' if zero else '#8a6200'}'>{r['구간']}</b> / {A.N_HI}</td><td>{r['트립']} / {A.T_HI}</td>"
                      f"<td>{'자료 없음' if zero else ' · '.join(need)}</td>"
                      f"<td>{', '.join(empty) if empty else '–'}</td></tr>")
            h += "</table><div class='foot'>부족한 것 = 기준까지 더 필요한 1분 구간·트립 수 · 4번 추가 시험 제안의 '빈 조합 채우기'·'경사 구간 보강' 근거</div>"
            st.markdown(h, unsafe_allow_html=True)

    if tab == TABS[1]:
        # ================= ② 예측 이탈 =================
        st.markdown("<div class='h3'>예측 이탈: 환경 요인으로 설명되는가</div>", unsafe_allow_html=True)
        out = A.outliers(season)
        with st.container(border=True, key="obox"):
            if out.empty:
                st.markdown("<div class='foot'>이 계절에는 이탈 트립이 없음</div>", unsafe_allow_html=True)
            else:
                h = "<table class='ot'><tr><th>트립</th><th>판정</th><th>분류</th><th>근거 (계절 평균과 크게 다른 조건)</th></tr>"
                for _, r in out.iterrows():
                    cs = A.causes(r["트립"])
                    cls = ("<span class='chip cb'>환경 요인으로 설명됨</span>" if cs else "<span class='chip cr'>환경 외 요인 의심</span>")
                    why = ", ".join(f"{a} ({b})" for a, b, _ in cs) if cs else "기록된 조건이 계절 평균과 비슷함 → 기록 대조·재시험으로 확인"
                    h += f"<tr><td><b><u>{r['트립']}</u></b></td><td>{chip(r)}</td><td>{cls}</td><td>{why}</td></tr>"
                h += "</table><div class='foot'>기록된 조건이 계절 평균에서 1.5 표준편차 이상 벗어나면 환경 요인으로 설명된 것으로 분류 · 아래에서 트립을 고르면 상세 표시</div>"
                st.markdown(h, unsafe_allow_html=True)

        # ================= ③ 이탈 트립 상세 =================
        st.markdown("<div class='h3'>이탈 트립 상세</div>", unsafe_allow_html=True)
        hi_e = ds[ds["에너지 판정"] == "많이 씀"]
        soc = ds[ds["SoC 판정"] == "빨리 줄어듦"]
        k = st.columns(3)
        chips = "".join(f"<span class='chip {'cr' if r['판정'] == '이상' else 'cy'}'>{short(r['트립'])} {judge(r['판정'])}</span>" for _, r in out.iterrows())
        k[0].markdown(f"<div class='kpi2' style='border-left:4px solid {C_HIGH}'><div class='lab'>이탈 트립</div><div class='big'>{len(out)}<span class='unit'>/ {N_TRIPS[season]}</span> {chips}</div></div>",
                      unsafe_allow_html=True)
        k[1].markdown(f"<div class='kpi2'><div class='lab'>에너지를 많이 쓴 1분 구간</div><div class='big'>{len(hi_e)}<span class='unit'>/ {len(ds)} · {len(hi_e) / len(ds) * 100:.1f}%</span></div></div>",
                      unsafe_allow_html=True)
        allhi = len(soc) and (soc["속도대"] == "60 이상").all()
        k[2].markdown(f"<div class='kpi2'><div class='lab'>SoC가 빨리 줄어든 1분 구간</div><div class='big'>{len(soc)}<span class='unit'>{' · 모두 고속' if allhi else ''}</span></div></div>",
                      unsafe_allow_html=True)

        mg = T["관리도"]
        mg = mg[mg["계절"] == season].reset_index(drop=True)
        c0, sg = mg["중심선"].iloc[0], mg["시그마"].iloc[0]
        with st.container(border=True, key="ccbox"):
            box_title(st, "트립별 예측 대비 실제 소모 (%)", f"<span class='sq' style='background:#a9adb8;border-radius:50%'></span>정상 "
                      f"<span class='sq' style='background:{C_HIGH};border-radius:50%'></span>예측보다 많이 씀 <span class='sq' style='background:{NAVY};border-radius:50%'></span>예측보다 적게 씀")
            fig = go.Figure()
            for a_, b_, c_ in [(c0 + 2 * sg, c0 + 4 * sg, "rgba(210,60,60,.08)"), (c0 - 4 * sg, c0 - 2 * sg, "rgba(74,104,150,.08)")]:
                fig.add_hrect(y0=a_, y1=b_, fillcolor=c_, line_width=0)
            for m_, dash in [(2, "dot"), (3, "dash")]:
                fig.add_hline(y=c0 + m_ * sg, line=dict(color="#e08080", width=1, dash=dash))
                fig.add_hline(y=c0 - m_ * sg, line=dict(color="#8a9bb8", width=1, dash=dash))
            fig.add_hline(y=c0, line=dict(color="#555", width=1))
            x = np.arange(len(mg))
            nm = mg["판정"] == "정상"
            near = mg["경계 근처"] == "예"
            fig.add_scatter(x=x[nm & ~near], y=mg.loc[nm & ~near, "차이(%)"], mode="markers", marker=dict(size=11, color="#a9adb8"),
                            text=mg.loc[nm & ~near, "트립"], hovertemplate="%{text}: %{y:+.1f}%<extra></extra>", showlegend=False)
            for i in mg.index[~nm | near]:
                r = mg.loc[i]
                col = C_HIGH if r["차이(%)"] > 0 else NAVY
                hollow = r["판정"] != "이상"
                fig.add_scatter(x=[i], y=[r["차이(%)"]], mode="markers+text", text=[f"{short(r['트립'])} {r['차이(%)']:+.1f}%"], textposition="middle right",
                                marker=dict(size=14 if r["판정"] == "이상" else 11, color="white" if hollow else col, line=dict(color=col if r["판정"] != "정상" else NAVY, width=2.5)),
                                hovertemplate=f"{r['트립']}: %{{y:+.1f}}% · {judge(r['판정'])}<extra></extra>", showlegend=False)
            layout(fig, 330, margin=dict(l=10, r=10, t=10, b=10))
            fig.update_xaxes(visible=False)
            fig.update_yaxes(tickvals=[c0 - 3 * sg, c0 - 2 * sg, c0, c0 + 2 * sg, c0 + 3 * sg], ticktext=["−3σ", "−2σ", "평균", "+2σ", "+3σ"],
                             range=[c0 - 4 * sg, c0 + 4 * sg], showgrid=False)
            st.plotly_chart(fig, width="stretch", key=f"cc_{season}", config={"displayModeBar": False})
            st.markdown("<div class='foot'>세로축 = 예측 대비 실제 소모 차이(%) · 판정 기준: 평균 ±2σ 초과 = 주의 / ±3σ 초과 = 크게 이탈 (σ = 표준편차) · 속이 빈 원 = 주의 또는 경계 근처</div>", unsafe_allow_html=True)

        trips = list(out["트립"]) + [t_ for t_ in mg.loc[mg["경계 근처"] == "예", "트립"] if t_ not in set(out["트립"])] + \
            sorted(t_ for t_ in mg["트립"] if t_ not in set(out["트립"]) and t_ not in set(mg.loc[mg["경계 근처"] == "예", "트립"]))
        lab = {t_: f"{t_} · {judge(mg.set_index('트립').loc[t_, '판정'])}" for t_ in trips}
        with st.container(border=True, key="tdhead"):
            L, R = st.columns([5, 1.3], vertical_alignment="center")
            trip = R.selectbox("트립", trips, format_func=lambda x: lab[x], key=f"trip_{season}", label_visibility="collapsed")
            r = mg.set_index("트립").loc[trip]
            tg = ds[ds["트립"] == trip].sort_values("구간번호")
            n_hi, n_soc = (tg["에너지 판정"] == "많이 씀").sum(), (tg["SoC 판정"] == "빨리 줄어듦").sum()
            ch = chip(r.to_dict()) if r["판정"] != "정상" else "<span class='chip cg'>정상</span>"
            L.markdown(f"<div class='tdh'><b>{trip}</b> {ch} "
                       f"실제 {r['실제(Wh/km)']:.0f} / 예측 {r['예측(Wh/km)']:.0f} Wh/km "
                       f"<span class='sq' style='background:{C_HIGH}'></span> 에너지 많이 쓴 구간 <span class='cnt'>{n_hi} / {len(tg)}</span> "
                       f"<span class='sq' style='background:{YEL}'></span> SoC 빨리 줄어든 구간 <span class='cnt'>{n_soc} / {len(tg)}</span></div>", unsafe_allow_html=True)

        L, R = st.columns([2.2, 1])
        with L.container(border=True, key="flowbox"):
            box_title(st, "1분 단위 흐름", f"<span class='sq' style='background:{GREY}'></span>실제 소모율 <span class='ln'></span>예측 "
                      f"<span class='sq' style='background:{C_HIGH}'></span>에너지 많이 씀 <span class='sq' style='background:{YEL}'></span>SoC 빨리 줄어듦")
            fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.1, row_heights=[0.6, 0.4], specs=[[{}], [{"secondary_y": True}]],
                                subplot_titles=("소모율 (Wh/km)", "속도 (km/h, 왼쪽 회색 막대) · 냉난방 (kW, 오른쪽 초록 선)"))
            col = [C_HIGH if e == "많이 씀" else (YEL if s_ == "빨리 줄어듦" else GREY) for e, s_ in zip(tg["에너지 판정"], tg["SoC 판정"])]
            y = tg["실제 소모율"].clip(upper=500)
            fig.add_bar(x=tg["구간번호"], y=y, marker_color=col, row=1, col=1, hovertemplate="%{x}분: %{customdata:.0f} Wh/km<extra></extra>",
                        customdata=tg["실제 소모율"])
            fig.add_scatter(x=tg["구간번호"], y=tg["교차검증 예측 소모율"], mode="lines", line=dict(color="#1f2430", width=2), row=1, col=1,
                            hovertemplate="예측 %{y:.0f}<extra></extra>")
            fig.add_bar(x=tg["구간번호"], y=tg["평균 속도(km/h)"], marker_color="#d5d8e0", row=2, col=1, hovertemplate="속도 %{y:.0f} km/h<extra></extra>")
            fig.add_scatter(x=tg["구간번호"], y=tg["냉난방 전력(kW)"], mode="lines+markers", line=dict(color=C_HVAC, width=2), marker=dict(size=4), row=2, col=1, secondary_y=True,
                            hovertemplate="냉난방 %{y:.2f} kW<extra></extra>")
            layout(fig, 470, showlegend=False, bargap=0.25)
            fig.update_xaxes(ticksuffix="분", showgrid=False)
            fig.update_yaxes(range=[0, max(6, tg["냉난방 전력(kW)"].max() * 1.2)], dtick=2, row=2, col=1, secondary_y=True, showgrid=False)
            fig.update_yaxes(rangemode="tozero", row=2, col=1, secondary_y=False)
            fig.update_annotations(font_size=12, font_color="#555", x=0, xanchor="left")
            st.plotly_chart(fig, width="stretch", key=f"flow_{trip}", config={"displayModeBar": False})
            st.markdown(f"<div class='foot'>{len(tg)}구간 · 두 그래프의 가로축(분)은 같음 · 500 위는 잘라 표시</div>", unsafe_allow_html=True)

        with R.container(border=True, key="causebox"):
            box_title(st, "원인 후보")
            tt = A.trip_table()
            rr = tt.loc[trip]
            ss = tt[tt["계절"] == season]
            h = "<table class='ct2'><tr><th>조건</th><th>이 트립</th><th>계절 평균</th></tr>"
            hits = []
            for c, u, hi, lo, dg, side in A.CAUSE:
                if c not in tt or pd.isna(rr[c]):
                    continue
                z = (rr[c] - ss[c].mean()) / ss[c].std()
                red = side != "none" and (z >= 1.5 or (side == "both" and z <= -1.5))
                if red:
                    hits.append(f"{c} {rr[c]:.{dg}f}{u} (평균 {ss[c].mean():.{dg}f}{u})")
                h += (f"<tr><td>{c}{' (거리 대비)' if u == '%' else ''}</td><td style='{'color:#b3261e;font-weight:700' if red else ''}'>{rr[c]:.{dg}f} {u}</td>"
                      f"<td>{ss[c].mean():.{dg}f} {u}</td></tr>")
            h += "</table><div class='foot' style='font-size:.85rem;color:#444'>" + (
                "계절 평균과 크게 다른 조건: " + ", ".join(hits) if hits else "계절 평균과 크게 다른 조건이 없음 → 기록 대조·재시험으로 확인할 대상") + "</div>"
            st.markdown(h, unsafe_allow_html=True)


def topics(season):
    """이후 시험에서 자세히 다룰 주제 (4페이지 추가 시험 제안에서 보여 줌, 2026-12-17 3페이지에서 옮김)"""
    d = A.seg()
    ds = d[d["계절"] == season]
    mg = T["관리도"]
    mg = mg[mg["계절"] == season].reset_index(drop=True)
    st.markdown("<div class='h3'>이후 시험에서 자세히 다룰 주제</div><div class='step'>지금 데이터로는 확정하지 못했지만 신호가 보여, 추가 시험에서 따로 나눠 확인할 항목</div>",
                unsafe_allow_html=True)
    L, R = st.columns(2)
    warm = mg[mg["출발 배터리(°C)"] >= 15]
    s5 = ds[ds["출발"] == "5분 이내"]
    w5, o5 = s5[s5["트립"].isin(warm["트립"])], s5[~s5["트립"].isin(warm["트립"])]
    r5 = lambda x: x["실제 에너지(Wh)"].sum() / x["이동 거리(km)"].sum() if len(x) else float("nan")
    sp_, _, _ = A.start_split(season)
    with L.container(key="t1"):
        st.markdown(
            f"<div class='tpc'><div class='tph'><b>사전 예열 (출발 전 컨디셔닝)</b><span class='chip cy'>추가 시험 주제</span></div>"
            f"<div class='tpd'>출발 5분 구간이 5분 이후보다 1 km당 {sp_['5분 이내']['합계'] - sp_['이후']['합계']:.0f} Wh 더 쓰는데, 출발 배터리가 따뜻했던 {season} 트립은 "
            f"{len(warm)}개뿐이라 예열 효과를 데이터로 나눠 볼 수 없음</div><div class='tpg'>"
            f"<div><div class='l'>출발 배터리 15°C 이상</div><div class='v'>{len(warm)}<span> / {N_TRIPS[season]}트립</span></div>"
            f"<div class='s'>{' · '.join(f'{short(a)} {b:.0f}°C' for a, b in zip(warm['트립'], warm['출발 배터리(°C)']))}</div></div>"
            f"<div><div class='l'>이 트립들의 예측 대비 실제</div><div class='v'>{' · '.join(f'{v:+.0f}' for v in warm['차이(%)'])}<span>%</span></div>"
            f"<div class='s'>음수 = 예측보다 적게 씀</div></div>"
            f"<div><div class='l'>출발 5분 소모율</div><div class='v'>{r5(w5):.0f}<span> vs {r5(o5):.0f}</span></div><div class='s'>따뜻한 배터리 vs 나머지 (Wh/km)</div></div></div>"
            f"<div class='tpa'><b>이후 시험에서 확인할 것</b> · 같은 경로·저온에서 예열 있음/없음을 반복하고 출발 배터리 온도와 실내 온도를 함께 기록해, 출발 5분 소모가 얼마나 줄어드는지 확인</div>"
            f"<div class='foot'>{len(warm)}트립은 우연일 수 있어 결론이 아닌 가설</div></div>", unsafe_allow_html=True)
    ex = extra(season)
    with R.container(key="t2"):
        if ex:
            st.markdown(
                f"<div class='tpc'><div class='tph'><b>정차 중 부하</b><span class='chip cy'>추가 시험 주제</span></div>"
                f"<div class='tpd'>1분 평균 구간으로 묶으면서 정차가 저속 구간에 섞였고, 정차 중에는 이동 거리가 0이라 Wh/km로 나타나지 않음</div><div class='tpg'>"
                f"<div><div class='l'>정차 시간 비중</div><div class='v'>{ex['정차비중']:.1f}<span>%</span></div><div class='s'>속도 1 km/h 미만 · 운행 시간 기준</div></div>"
                f"<div><div class='l'>정차 중 쓴 에너지</div><div class='v'>{ex['에너지비중']:.1f}<span>%</span></div><div class='s'>전체 에너지 대비 · 그중 냉난방 {ex['냉난방비중']:.0f}%</div></div>"
                f"<div><div class='l'>정차 중 평균 소비 전력</div><div class='v'>{ex['전력']:.1f}<span> kW</span></div><div class='s'>{A.HEAT_W[season]} {ex['히터']:.1f} kW 포함</div></div></div>"
                f"<div class='tpa'><b>이후 시험에서 확인할 것</b> · 신호가 많은 도심 경로와 적은 경로를 비교하고 정차 중 냉난방을 켜고 꺼서, 정차 부하를 시간당(kW) 지표로 분리</div>"
                f"<div class='foot'>초 단위 주행 기록({ex['n']}트립)에서 따로 계산한 값 · 1분 구간 분석에는 포함되지 않음</div></div>", unsafe_allow_html=True)
