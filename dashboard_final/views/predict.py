# 2 에너지 소비 예측: ① 이 조건이면 얼마나 쓰나 → ② 그 숫자를 믿어도 되나
import numpy as np
import streamlit as st

from common import (
    C_BASE, C_HIGH, C_LINE, C_LOW,
    GREEN, LEVELS, LEVEL_FULL, RED, SLOPES, SPEEDS,
    SPEED_LABEL, SPEED_WORD, T, TEMPS, TEMP_LABEL, WH,
    box_title, cond_row, div_rows, energy, kpi, max_distance,
    seg_all, signal,
)


def render(season, tag):
    """season = "겨울"/"여름", tag = 여름이면 " (참고)"."""
    st.markdown("<div class='sec'>이 조건으로 얼마나 쓰고 어디까지 가나</div>"
                "<div class='step'>① 이 조건이면 얼마나 쓰나 → ② 그 숫자를 믿어도 되나</div>", unsafe_allow_html=True)
    c = T["조건"]
    F_, M_ = st.columns([1, 3], gap="medium")
    with F_.container(border=True, key="filterbox"):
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
        with st.container(border=True, key="usebox"):
            parts = [("주행", drive_wh, C_BASE), ("출발 5분 냉난방", h5, C_HIGH), ("5분 이후 냉난방", hl, "#e88b87")]
            bar = "".join(f"<div style='width:{w / tot * 100:.2f}%;background:{cl};color:#fff;text-align:center;font-size:.8rem;"
                          f"line-height:28px;overflow:hidden;white-space:nowrap'>{w / tot * 100:.0f}%</div>" for _, w, cl in parts if w > 0)
            leg = " &nbsp; ".join(f"<span style='color:{cl}'>■</span> {n_} <b>{w / tot * 100:.0f}%</b> ({w / 1000:.2f} kWh)" for n_, w, cl in parts)
            st.markdown(f"<div class='bt'><span>에너지가 어디에 쓰이나</span><span class='btr'>{dist} km · 합계 {tot / 1000:.2f} kWh</span></div>"
                        f"<div style='display:flex;gap:2px;border-radius:6px;overflow:hidden'>{bar}</div>"
                        f"<div class='sub' style='margin-top:8px;font-size:.88rem'>{leg}</div>", unsafe_allow_html=True)
        with st.container(border=True, key="basisbox"):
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
            items = [(n_, v, C_HIGH if v > 0 else C_LOW, f"{v:+.0f} ({v / base * 100:+.0f}%)")
                     for n_, v in sorted(FAC, key=lambda x: abs(x[1]), reverse=True)]
            items.append((f"합계 → 예측 {pred_rate:.0f}", tot_, C_LINE, f"{tot_:+.0f} ({tot_ / base * 100:+.0f}%)"))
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
                dist = sim["이동 거리(km)"].sum()
                real = sim["실제 에너지(Wh)"].sum() / dist
                pred_s = sim["예측 에너지(Wh)"].sum() / dist   # 같은 구간의 교차검증 예측 (트립 하나씩 빼고 학습)
                row_ = lambda lab, v, c: (f"<div style='white-space:nowrap;display:flex;align-items:baseline;gap:10px'>"
                                          f"<span class='sub' style='width:28px'>{lab}</span><span class='big' style='color:{c}'>{v:.0f}</span>"
                                          f"<span class='unit'>Wh/km</span></div>")
                a2.markdown("<div class='lab'><b>실측 vs 예측</b> · 비슷한 과거 구간</div>"
                            + row_("실측", real, "#1f2430") + row_("예측", pred_s, "#555")
                            + f"<div class='sub'>예측이 실측보다 {(pred_s / real - 1) * 100:+.0f}%</div>"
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
            st.markdown("<div class='foot'>비슷한 과거 구간·신뢰도는 출발 5분 이후 1분 구간 기준, 실측·예측 모두 에너지 합 ÷ 거리 합. 오차는 트립 하나씩 빼고 학습한 최종 모델 예측과 실제의 차이예요. "
                        "1분 구간은 짧아서 트립 전체 오차(① 전체 데이터의 예측 오차)보다 크게 나와요.</div>", unsafe_allow_html=True)
