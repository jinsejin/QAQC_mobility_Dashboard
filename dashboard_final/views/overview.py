# 1 전체 데이터: 핵심 숫자 4개 · 하위 탭(조건별 실제 소모율 / 소모율 높은 조건 순위) · 이탈 알림 · 정의
import numpy as np
import pandas as pd
import streamlit as st

from common import (
    C_GREY, C_HIGH, C_LOW,
    HEAT, LEVELS, N_TRIPS, PERF_BASE, PERF_MODEL, SPEEDS,
    SPEED_WORD, T, TEMPS, TEMP_LABEL, WH, bar_rows,
    box_title, go_trip, kpi, md, pick, seg_all,
    short, flow_header, handoff,
)


def render(season, tag):
    """season = "겨울"/"여름", tag = 여름이면 " (참고)"."""
    flow_header(0, "정체·오르막·출발 직후처럼 소비가 큰 조건을 찾고, 그중 난방(냉난방)이 전체 소비의 몇 %인지 봐요. 난방과 다른 조건을 비교해야 다음 시험에서 난방 설정을 더 잘게 나눌지, 속도·경사 조건을 더 다양하게 달릴지 정할 수 있어요")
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
        f"{other} {a_o:.0f}의 약 {a_s / a_o:.1f}배 (우리 시험 데이터 기준)")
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
                    colr = C_HIGH if v > a_s * 1.05 else (C_LOW if v < a_s * 0.95 else C_GREY)
                    items.append((nm, v, colr, f"{int(r_['1분 구간수'])}구간 · {int(r_['트립수'])}트립"))
                return h + bar_rows(items, vmax, a_s)

            c1, c2 = st.columns(2, gap="large")
            c1.markdown("<div class='cw'>" + "".join(group_html(g) for g in ["냉난방", "경사", "외기온"]) + "</div>", unsafe_allow_html=True)
            c2.markdown("<div class='cw'>" + "".join(group_html(g) for g in ["속도대", "출발 구분"]) + "</div>", unsafe_allow_html=True)
            sw = lambda c: f"<span style='display:inline-block;width:11px;height:11px;border-radius:2px;background:{c};vertical-align:-1px;margin-right:4px'></span>"
            st.markdown("<div class='foot' style='margin-top:10px;text-align:right'>"
                        f"{sw(C_HIGH)}평균보다 5% 넘게 많이 씀 &nbsp;&nbsp;{sw(C_GREY)}평균 ±5% 안 &nbsp;&nbsp;{sw(C_LOW)}평균보다 5% 넘게 적게 씀"
                        " &nbsp;&nbsp;<b style='color:#1f2430'>│</b> 세로선 = 계절 평균</div>",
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
                colr = C_HIGH if v > a_s * 1.04 else (C_LOW if v < a_s * 0.95 else C_GREY)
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
            for i0 in range(0, len(items), 2):
                chunk = items[i0:i0 + 2]
                spec = [0.6] + sum([[1.4, 2.7] for _ in chunk], []) + ([4.0] if len(chunk) == 1 else [])
                cs = st.columns(spec, vertical_alignment="center", gap="small")
                cs[0].markdown(f"<div class='alab'>이탈 알림{tag}</div>" if i0 == 0 else "", unsafe_allow_html=True)
                for j, (t, jd, v) in enumerate(chunk):
                    kind = "e" if jd == "이상" else "w"
                    cs[1 + 2 * j].button(f"{short(t)} {'이탈' if jd == '이상' else '주의'} ({v:+.1f}%)", key=f"al{kind}_{season}_{t}",
                                         on_click=go_trip, args=(season, t), width="stretch")
                    cs[2 + 2 * j].markdown(f"<div class='arz'>원인 후보: {reasons(t)}</div>", unsafe_allow_html=True)
    else:
        st.markdown(f"<div class='banner' style='background:#e8f4ea;color:#2e7d32;padding:12px 18px'>"
                    f"{season} {len(mg)}트립 모두 정상 범위 안이에요.</div>", unsafe_allow_html=True)

    # ---- 하단: 소모율 정의와 사용 트립 수 ----
    st.markdown(f"<div class='foot' style='margin-top:14px'>소모율(Wh/km) = 배터리 전압 × 전류로 구한 순소비 에너지 ÷ 이동 거리 (회생으로 되찾은 에너지를 뺀 순소비, 1분 구간을 합산). "
                f"SoC 1%p = {WH:.0f} Wh. 사용 데이터: {seg_all['트립'].nunique()}트립 (겨울 {N_TRIPS['겨울']} · 여름 {N_TRIPS['여름']}), "
                f"1분 구간 {len(seg_all):,}개. 예측 오차는 트립 하나씩 빼고 검증한 값이에요.</div>", unsafe_allow_html=True)
    big = sh[season] >= 20
    handoff(0, [(f"{season} 난방(냉난방) 몫 {sh[season]:.0f}% → 20% 이상이라 **냉난방 설정을 더 잘게 나눠 시험** (4페이지 '냉난방 설정 나누기')" if big else
                 f"{season} 냉난방 몫 {sh[season]:.0f}% → 20% 미만이라 냉난방보다 **속도·경사 조건을 더 다양하게 시험** (4페이지 '자료 채우기')"),
                "구간·트립 수가 적은 조건 → 직접 달려서 채울 조건 (4페이지 '자료 채우기')"])
