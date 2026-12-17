# 4 추가 시험 제안: 1~3번 결과(확인된 조건 · 표본 부족 · 특이사항)를 모아 이후 실험 항목과 우선순위를 정리
import pandas as pd
import streamlit as st

import analysis as A
from views import gaps
from common import C_HIGH, N_TRIPS, NAV, S, T, TEMP_LABEL, gap_text, judge, short


def go(p, f=None, g=None):
    if g:
        S["gtab"] = g
    if f:
        S["factor"] = f
    if p == NAV[1]:
        S["p2mode"] = "요인 분석"
    S["pg"] = p


def nice(season, key):
    """모델 항목 이름 → 화면 이름"""
    if key == "출발 후 5분 이내":
        return "출발 5분 구간"
    if " × " in key:
        a, b = key.split(" × ")
        return f"{A.label(season, '속도', a.split('=')[1], False)} × {A.HEAT_W[season]} {b.split('=')[1].split(' (')[0]} (겹칠 때)"
    f, lv = key.split("=")
    fac = {v: k for k, v in A.COL.items()}[f]
    return A.label(season, fac, lv)


def render(season, tag):
    mo = A.model(season)
    co, ag = mo["coef"], mo["agree"]
    g = A.sample_grid(season)
    d = A.seg()
    ds = d[d["계절"] == season]
    out = A.outliers(season)
    mg = T["관리도"]
    mg = mg[mg["계절"] == season]
    sp, share, conc = A.start_split(season)
    soc = ds[ds["SoC 판정"] == "빨리 줄어듦"]
    st.markdown(f"<div class='pgh'><span class='pgt'>추가 시험 제안 <span class='chip cg' style='font-size:.75rem'>초안</span></span></div>", unsafe_allow_html=True)

    # ---- 카드 3개 ----
    conf = [(k, v) for k, v in co.items() if ag[k] and abs(v) >= 5]
    conf.sort(key=lambda x: -abs(x[1]))
    unsure = [nice(season, k) for k, v in co.items() if not ag[k] and " × " not in k]
    lack = g[~g["충분"]]
    slope = g[g["경사"] != "평지"]
    full = ds.groupby(["외기온 단계", "속도대", "경사 단계", "냉난방 단계"]).size()
    zero = g[g["구간"] == 0]
    warm = mg[mg["출발 배터리(°C)"] >= 15]
    neg = ds[ds["실제 소모율"] < 0]
    ex = None
    if A.EXTRA.exists():
        e = pd.read_csv(A.EXTRA, encoding="utf-8-sig")
        e = e[(e["계절"] == season) & e["트립"].isin(ds["트립"].unique())]
        ex = e["정차 시간(초)"].sum() / (e["운행 시간(분)"].sum() * 60) * 100
    hs = ds[ds["속도대"] == "60 이상"]["평균 속도(km/h)"]

    c = st.columns(3)
    with c[0].container(border=True, key="dc1"):
        st.markdown(f"<div class='dch'><b>확인된 조건·구간 (2번 요인 분석)</b></div><div class='dcs'>{season} · 다른 조건 고정 시 효과 (Wh/km), 교차검증 5묶음 방향 일치</div>"
                    + "".join(f"<div class='dcr'><span>{nice(season, k)}</span><b style='color:{C_HIGH if v > 0 else '#2f5a9e'}'>{v:+.0f}</b></div>" for k, v in conf[:7])
                    + (f"<div class='foot'>방향이 불확실한 조건: {', '.join(unsure)}</div>" if unsure else ""), unsafe_allow_html=True)
        st.button("2번 보기 ›", key="d_go2", on_click=go, args=(NAV[1],), type="tertiary")
    bl = [f"경사가 있는 기온·속도·경사 조합 {int((~slope['충분']).sum())}/{len(slope)}개가 표본 부족 (평지 조합은 {'모두 충분' if g[g['경사'] == '평지']['충분'].all() else '일부 부족'})",
          f"냉난방까지 나누면 81칸 중 {81 - len(full)}칸은 학습 자료가 전혀 없음"]
    if len(zero):
        bl.append("자료가 0인 기온·속도·경사 조합: " + ", ".join(f"{TEMP_LABEL[r['기온']]} · {A.label(season, '속도', r['속도'], False)} · {r['경사']}" for _, r in zero.iterrows()))
    bl.append(f"고속(60 km/h 이상) 한 칸에 1분 평균 {hs.min():.0f}~{hs.max():.0f} km/h가 섞여 있어 90 km/h 초과를 따로 볼 수 없음")
    if ex is not None:
        bl.append(f"정차 구간은 1분 평균 속에 섞여 따로 분석하지 못함 ({season} 운행 시간의 {ex:.1f}%)")
    bl.append(f"출발 배터리가 따뜻한(15°C 이상) {season} 트립은 {len(warm)}개뿐이라 예열 효과를 나눠 볼 수 없음")
    with c[1].container(border=True, key="dc2"):
        st.markdown("<div class='dch'><b>표본 부족 (3번 표본 부족 조건)</b></div>" + "".join(f"<div class='dcb'>{b}</div>" for b in bl), unsafe_allow_html=True)
        st.button("3번 보기 ›", key="d_go3a", on_click=go, args=(NAV[2], None, "표본 부족 조건"), type="tertiary")
    sl = []
    for _, r in out.iterrows():
        cs = A.causes(r["트립"])
        sl.append(f"{r['트립']} {judge(r['판정'])} ({gap_text(r['차이(%)'])}): "
                  + ("환경 요인으로 설명됨 · " + ", ".join(f"{a} ({b})" for a, b, _ in cs) if cs else "환경 외 요인 의심 → 기록 대조·재시험"))
    if len(soc):
        sl.append(f"SoC가 빨리 줄어든 1분 구간 {len(soc)}개" + (" · 모두 고속 (저온 고전류에서 전압 강하)" if (soc["속도대"] == "60 이상").all() else ""))
    sl.append(f"소모율이 음수인 1분 구간 {len(neg) / len(ds) * 100:.1f}% · 감속·정차 중 회생 우세 (에너지 영향 {abs(neg['실제 에너지(Wh)'].sum()) / ds['실제 에너지(Wh)'].sum() * 100:.1f}%)")
    with c[2].container(border=True, key="dc3"):
        st.markdown("<div class='dch'><b>특이사항 (3번 예측 이탈)</b></div>" + "".join(f"<div class='dcb'>{b}</div>" for b in sl), unsafe_allow_html=True)
        st.button("3번 보기 ›", key="d_go3b", on_click=go, args=(NAV[2], None, "예측 이탈 트립"), type="tertiary")

    # ---- 이후 시험 주제 (3페이지에서 옮겨 옴) ----
    with st.container(key="topicbox"):
        gaps.topics(season)

    # ---- 추가 시험 제안 요약 ----
    def ce(k):
        return co.get(k, 0.0)
    hv = A.LV[season]["냉난방 단계"]
    inter_hi = ce(f"속도대=30 미만 × 냉난방 단계={hv[2]}")
    lv, avg = A.levels(season)
    jam_hi = ds[(ds["속도대"] == "30 미만") & (ds["냉난방 단계"] == hv[2])]
    jam_hi_v = jam_hi["실제 에너지(Wh)"].sum() / jam_hi["이동 거리(km)"].sum() if len(jam_hi) else float("nan")
    cold = A.order(season, "출발 기온")[0]
    rows = [
        ("사전 컨디셔닝 비교", "비교 시험 · 위 주제 후속", "출발 전 예열로 출발 직후 냉난방 부담이 얼마나 줄어드는지 확인",
         f"같은 경로 · {TEMP_LABEL[cold]} · 출발 전 예열 있음/없음 각 5회 이상 · 출발 배터리 온도 기록",
         f"출발 5분 구간 효과 {ce('출발 후 5분 이내'):+.0f} Wh/km · 냉난방 에너지의 {conc:.0f}%가 출발 5분 구간 · 출발 배터리가 따뜻했던 "
         + "·".join(f"{short(a)}({b:.0f}°C)" for a, b in zip(warm['트립'], warm['출발 배터리(°C)'])) + "이 예측보다 적게 씀", "높음"),
        (f"{'저온' if season == '겨울' else '고온'} · 정체 · 냉난방 높음 반복 측정", "보강 시험", "정체와 냉난방 높음이 겹칠 때의 효과를 기온 단계별로 확정",
         f"{' · '.join(TEMP_LABEL[t] for t in (A.order(season, '출발 기온')[:2] if season == '겨울' else A.order(season, '출발 기온')[1:]))} · 30 km/h 미만 시가지 · {A.HEAT_W[season]} 높음 · 단계별 30구간 · 5트립 이상",
         f"정체 × {A.HEAT_W[season]} 높음 {inter_hi:+.0f} Wh/km · 실측 {jam_hi_v:.0f} Wh/km ({season} 평균의 {jam_hi_v / avg:.1f}배)", "높음"),
        ("경사 구간 보강", "보강 시험", "오르막 · 내리막 효과를 기온 · 속도대별로 분리",
         "±0.7% 넘는 경사가 긴 경로 · 정체 · 중속 · 고속 각각 반복",
         f"경사 조합 {int((~slope['충분']).sum())}/{len(slope)} 표본 부족 · 오르막 {ce('경사 단계=오르막'):+.0f} Wh/km", "높음"),
        ("고속 구간 세분", "보강 시험", "90 km/h 초과 효과를 따로 측정해 모델 속도대 보강",
         "고속도로 정속 60~90 · 90~110 · 110 km/h 초과 구간", f"고속 한 칸에 {hs.min():.0f}~{hs.max():.0f} km/h 혼재 · SoC 빨리 줄어든 구간 {len(soc)}개가 고속", "중간"),
        ("빈 조합 채우기", "보강 시험", "학습 자료가 없거나 적은 조합을 직접 달려서 채움",
         ("자료 0 조합: " + ", ".join(f"{TEMP_LABEL[r['기온']]} · {A.label(season, '속도', r['속도'], False)} · {r['경사']}" for _, r in zero.iterrows())) if len(zero) else "표본 부족 조합 우선",
         f"표본 부족 {len(lack)}/{len(g)} 조합 · 냉난방까지 81칸 중 {81 - len(full)}칸 자료 없음", "중간"),
        ("정차 중 부하 분리", "비교 시험 · 위 주제 후속", "정차 중 냉난방 부하를 시간당(kW) 지표로 분리",
         "신호가 많은 도심 경로 vs 적은 경로 · 정차 중 냉난방 켜고 끄기", f"정차 시간 비중 {ex:.1f}% · 1분 구간 분석에서 빠짐" if ex is not None else "정차 구간이 1분 평균에 섞임", "중간"),
        ("이탈 트립 재시험", "확인 시험 · 3번 예측 이탈", "예측에서 크게 벗어난 트립이 환경 때문인지 다른 요인 때문인지 확인",
         ", ".join(out["트립"]) + " 경로·조건 재주행 · 기록 대조" if len(out) else "해당 없음",
         " · ".join(f"{short(r['트립'])} {judge(r['판정'])} (예측 대비 {r['차이(%)']:+.0f}%)" for _, r in out.iterrows()) or "이탈 없음", "낮음"),
    ]
    pr = {"높음": "cr", "중간": "cy", "낮음": "cg"}
    h = ("<div class='bt'><span>추가 시험 제안 요약</span><span class='btr'>우선순위: 영향 크기와 현재 표본 부족 정도를 함께 고려</span></div>"
         "<table class='dt'><colgroup><col style='width:17%'><col style='width:20%'><col style='width:25%'><col style='width:30%'><col style='width:8%'></colgroup><tr><th>시험</th><th>목적</th><th>시험 조건</th><th>근거</th><th>우선순위</th></tr>")
    for i, (nm, kind, goal, cond, why, p) in enumerate(rows, 1):
        h += (f"<tr><td><b>{i}. {nm}</b><div class='s'>{kind}</div></td><td>{goal}</td><td>{cond}</td><td>{why}</td>"
              f"<td><span class='chip {pr[p]}'>{p}</span></td></tr>")
    h += "</table>"
    with st.container(border=True, key="dtbox"):
        st.markdown(h, unsafe_allow_html=True)
