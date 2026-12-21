# 2 요인별 상세 분석 > 조합 예측 · 민감도 분석 (2026-12-21 아티팩트 디자인)
# 조건(출발 기온·속도·경사·5분 이후 냉난방·거리·출발 잔량)을 고르면 안전 방식(1_조건표)으로 필요 에너지를 계산:
#   총 에너지 = 주행(출발 5분 거리 × 출발 5분 주행 소모율 + 나머지 × 일반 주행 소모율)
#             + 출발 5분 냉난방(상위 90% 전력 × 5분) + 5분 이후 냉난방(단계 전력 × 남은 운전 시간)
#   배터리 1%p = 228 Wh, 여유 20%(× 1.2), 도착 때 남길 잔량 20%
import math

import streamlit as st

import analysis as A
import ui
from common import LEVELS, SLOPES, SPEEDS, T, TEMPS, TEMP_LABEL, WH

RES, MARGIN = 20, 1.2
TEMP_T = {"3 이하": "3°C 이하", "3 초과~5 이하": "3°C 초과 5°C 이하", "5 초과": "5°C 초과",
          "20 이하": "20°C 이하", "20 초과~25 이하": "20°C 초과 25°C 이하", "25 초과": "25°C 초과"}
SPEED_T = {"30 미만": "30 km/h 미만", "30~60": "30 km/h 이상 60 km/h 미만", "60 이상": "60 km/h 이상"}
SPEED_S = {"30 미만": "30 km/h 미만", "30~60": "30~60 km/h", "60 이상": "60 km/h 이상"}
SLOPE_T = {"내리막": "내리막 (−0.7% 이하)", "평지": "평지 (−0.7% 초과 0.7% 이하)", "오르막": "오르막 (0.7% 초과)"}
BAN = [("주행 가능", "#e8f5ec", "#1d6b35", "#b9dfc4"), ("주의", "#fff6e0", "#8a5a00", "#f3dfa8"), ("충전 필요", "#fdecec", "#9b2222", "#f2b8b8")]


def row_of(season, temp, speed, slope, level):
    c = T["조건"]
    return c[(c["계절"] == season) & (c["외기온 단계"] == temp) & (c["속도대"] == speed) &
             (c["경사 단계"] == slope) & (c["5분 이후 난방"] == level)].iloc[0]


def calc(r, L, soc):
    d, v = r["출발 5분 이동 거리(km)"], r["속도대 평균 속도(km/h)"]
    ds = min(L, d)
    drive = ds * r["주행 소모율 출발 5분(Wh/km)"] + (L - ds) * r["주행 소모율 일반(Wh/km)"]
    heat5 = r["출발 5분 난방 전력 상위90%(kW)"] * 1000 * (5 / 60) * (ds / d)
    after = r["5분 이후 난방 전력(kW)"] * 1000 * (L - ds) / v
    total = drive + heat5 + after
    use = total / WH
    return {"drive": drive, "h5": heat5, "ha": after, "total": total, "use": use, "arrive": soc - use,
            "safe": soc - use * MARGIN, "mins": 5 * ds / d + (L - ds) / v * 60, "t5": 5 * ds / d, "ta": (L - ds) / v * 60}


@st.cache_data
def similar(season, temp, speed, slope, lvf):
    """출발 5분 이후 1분 구간 중 같은 조건의 실측 소모율: 기온·속도·경사·냉난방이 모두 같은 구간(10구간 이상), 아니면 속도·냉난방만 같은 구간"""
    d = A.seg()
    d = d[(d["계절"] == season) & (d["구간번호"] > 5)]
    g5 = d[(d["외기온 단계"] == temp) & (d["속도대"] == speed) & (d["경사 단계"] == slope) & (d["냉난방 단계"] == lvf)]
    if len(g5) >= 10:
        g, all4 = g5, True
    else:
        g, all4 = d[(d["속도대"] == speed) & (d["냉난방 단계"] == lvf)], False
    if not len(g):
        return None
    return g["실제 에너지(Wh)"].sum() / g["이동 거리(km)"].sum(), len(g), g["트립"].nunique(), all4


def render(season, tag):
    c = T["조건"]
    cs = c[c["계절"] == season]
    lv_kw = {lv: cs.loc[cs["5분 이후 난방"] == lv, "5분 이후 난방 전력(kW)"].iloc[0] for lv in LEVELS}
    F_, M_ = st.columns([1, 3.1], gap="medium")
    with F_.container(border=True, key="filterbox"):
        temp = st.selectbox("출발 기온", TEMPS[season], index=1, format_func=TEMP_T.get, key=f"sim_temp_{season}")
        auto = cs[(cs["외기온 단계"] == temp) & (cs["자동 기본값"] == "예")]["5분 이후 난방"].iloc[0]
        speed = st.selectbox("주행 속도", SPEEDS, index=1, format_func=SPEED_T.get, key="sim_speed")
        slope = st.selectbox("경사", SLOPES, index=1, format_func=SLOPE_T.get, key="sim_slope")
        level = st.selectbox("5분 이후 냉난방", LEVELS, index=LEVELS.index(auto), key=f"sim_lv_{season}_{temp}",
                             format_func=lambda x: f"{x} ({lv_kw[x]:.2f} kW)" + (" · 기본값" if x == auto else ""))
        dist = st.number_input("운행 거리 (km)", 1, 100, 20, 1, key="sim_dist")
        soc = st.slider("출발 잔량 (%)", 1, 100, 80, 1, key="sim_soc")
        st.markdown("<div class='ax-note'>출발 후 5분 냉난방은 자동 계산 (과거 상위 90% 전력)</div>", unsafe_allow_html=True)

    r = row_of(season, temp, speed, slope, level)
    k = calc(r, dist, soc)
    max_d = max_d0 = 0.0
    x = 0.5
    while x <= 400:
        kk = calc(r, x, soc)
        if kk["safe"] >= RES:
            max_d = x
        if kk["arrive"] < 0:
            break
        max_d0 = x
        x += 0.5
    need = math.ceil(k["use"] * MARGIN + RES)
    lvl = 0 if k["safe"] >= 20 else 1 if k["safe"] >= 10 else 2
    ban = BAN[lvl]

    with M_:
        # ---- 숫자 카드 4개 ----
        kc = st.columns(4, gap="small")
        cards = [
            ("필요 에너지", f"{k['total'] / 1000:.2f}", "kWh", f"배터리 {k['use']:.1f}%p · 약 {k['mins']:.0f}분 운전", None),
            ("도착 SoC", "도착 불가" if k["arrive"] < 0 else f"{k['arrive']:.1f}", "" if k["arrive"] < 0 else "%",
             "여유 20% 반영 시 " + ("0% 미만" if k["safe"] < 0 else f"{k['safe']:.1f}%"), None),
            ("갈 수 있는 최대 거리", f"{max_d:.0f}" if max_d else "없음", "km" if max_d else "", f"잔량 20% 남김 · 0%까지 {max_d0:.0f} km", None),
            ("필요한 최소 출발 SoC", "100 초과" if need > 100 else str(need), "%",
             f"현재 {soc}%로 충분" if soc >= need else f"현재 {soc}% · {need - soc}%p 부족", ban),
        ]
        for col, (lab, big, unit, sub, b) in zip(kc, cards):
            box = (f"background:{b[1]};border:1px solid {b[3]}" if b else "background:#fff;border:1px solid #e6e8ee")
            chip = (f"<span class='ch' style='color:{b[2]};border:1px solid {b[3]}'>{b[0]}</span>" if b else "")
            col.markdown(f"<div class='ax-kpi s' style='{box}'><span class='l'>{lab}</span>"
                         f"<span class='bw'><span class='b' style='{('color:' + b[2]) if b else ''}'>{big}<span class='u'>{unit}</span></span>{chip}</span>"
                         f"<span class='s'>{sub}</span></div>", unsafe_allow_html=True)

        # ---- 소모 에너지 구성비 ----
        with st.container(border=True, key="usebox"):
            parts = [("주행", k["drive"], ""),
                     ("출발 5분 냉난방", k["h5"], f"· {max(1, round(k['t5']))}분 · {r['출발 5분 난방 전력 상위90%(kW)']:.1f} kW (상위 90%)"),
                     ("5분 이후 냉난방", k["ha"], f"· {max(1, round(k['ta']))}분 · " +
                      (f"{r['5분 이후 난방 전력(kW)']:.1f}" if r["5분 이후 난방 전력(kW)"] >= 1 else f"{r['5분 이후 난방 전력(kW)']:.2f}") + " kW")]
            pcs = [round(v / k["total"] * 100) for _, v, _ in parts]
            h = "<div class='ax-h'>" + ui.h3("소모 에너지 구성비", 15) + "</div><div class='ax-sb' style='height:28px'>"
            h += "".join(f"<div style='flex:{max(v, 1)} 1 0;background:{ui.PC[i]}'>{pcs[i]}%" + "</div>" if pcs[i] >= 8 else
                         f"<div style='flex:{max(v, 1)} 1 0;background:{ui.PC[i]}'></div>" for i, (_, v, _) in enumerate(parts))
            h += "</div><div class='ax-lg' style='font-size:13px'>" + "".join(
                f"<span style='display:inline-flex;align-items:center;gap:6px;margin-right:24px'><span style='width:10px;height:10px;border-radius:2px;background:{ui.PC[i]}'></span>"
                f"{nm} <b>{pcs[i]}%</b><span style='color:#5f6170'>{ex}</span></span>" for i, (nm, _, ex) in enumerate(parts)) + "</div>"
            st.markdown(h, unsafe_allow_html=True)

        # ---- 요인 변경 시 필요 에너지 변화 ----
        cur = {"출발 기온": temp, "속도": speed, "경사": slope, "냉난방": level}
        opts = {"냉난방": (LEVELS, lambda v: v), "속도": (SPEEDS, SPEED_S.get), "경사": (SLOPES, lambda v: v),
                "출발 기온": (TEMPS[season], TEMP_LABEL.get)}
        sens = []
        for fac, (vals, lab) in opts.items():
            for v in vals:
                if v == cur[fac]:
                    continue
                a = dict(cur, **{fac: v})
                k2 = calc(row_of(season, a["출발 기온"], a["속도"], a["경사"], a["냉난방"]), dist, soc)
                sens.append((fac, lab(v), (k2["total"] - k["total"]) / 1000, (k2["drive"] - k["drive"]) / 1000,
                             (k2["h5"] + k2["ha"] - k["h5"] - k["ha"]) / 1000))
        mx = max([abs(s[2]) for s in sens] + [0.01])
        ff = lambda v: ("+" if v > 0.005 else "−" if v < -0.005 else "") + f"{abs(v):.2f}"
        with st.container(border=True, key="sensbox"):
            h = ("<div class='ax-h'>" + ui.h3("요인 변경 시 필요 에너지 변화 (kWh)", 15) +
                 f"<span class='ax-r'>현재 {k['total'] / 1000:.2f} kWh 기준</span></div><div class='ax-sens'>")
            for fac, nm, dv, dd, dh in sens:
                zd, zh = abs(dd) < 0.005, abs(dh) < 0.005
                why = ("변화 거의 없음" if zd and zh else "주행만 (냉난방 변화 없음)" if zh else "냉난방만 (주행 변화 없음)" if zd else
                       ("주로 주행" if abs(dd) >= abs(dh) else "주로 냉난방") + f" (주행 {ff(dd)}, 냉난방 {ff(dh)})")
                w = abs(dv) / mx * 50
                vc = "#b02a2a" if dv > 0.005 else ("#1f4e8a" if dv < -0.005 else "#5f6170")
                pos = f"left:50%;width:{w:.1f}%" if dv >= 0 else f"right:50%;width:{w:.1f}%"
                h += (f"<div class='it'><div class='hd'><span><small>{fac}</small> {nm}</span><b style='color:{vc}'>{ff(dv)}</b></div>"
                      f"<div class='tr'><div class='z'></div><div class='bar' style='{pos};background:{'#e88a8a' if dv > 0 else '#9bbbe6'}'></div></div>"
                      f"<span class='w'>{why}</span></div>")
            h += ("</div><div class='ax-note' style='border-top:1px solid #eef0f4;padding-top:8px'>" + ui.legend_sq("#e88a8a", "더 씀") +
                  ui.legend_sq("#9bbbe6", "덜 씀") + "· 변화 원인을 주행·냉난방으로 나눠 표시 · 나머지 요인과 거리는 그대로</div>")
            st.markdown(h, unsafe_allow_html=True)

        # ---- 예측 근거 ----
        steady = r["주행 소모율 일반(Wh/km)"] + r["5분 이후 난방 전력(kW)"] * 1000 / r["속도대 평균 속도(km/h)"]
        sm = similar(season, temp, speed, slope, r["5분 이후 난방 기준"])
        if sm:
            act, n_s, n_t, all4 = sm
            grade = "표본 부족" if (not all4 or n_s < 10 or n_t < 3) else ("표본 충분" if n_s >= 30 and n_t >= 5 else "표본 보통")
            diff = (act / steady - 1) * 100
        else:
            grade, diff = "표본 부족", None
        gb = {"표본 충분": ("#e8f5ec", "#1d6b35"), "표본 보통": ("#eef0f4", "#4a4c58"), "표본 부족": ("#fdecec", "#9b2222")}[grade]
        with st.container(border=True, key="basisbox"):
            h = ("<div class='ax-h' style='justify-content:flex-start;gap:8px'>" + ui.h3("예측 근거", 15) + ui.chip(grade, *gb) + "</div>"
                 "<div class='ax-ev'><div><span class='l'>유사 구간 실제 소모율 / 예측 소모율</span>"
                 f"<span class='n'>{(f'{act:.0f}' if sm else '−')}<i> / {steady:.0f}</i><u>Wh/km</u></span>"
                 f"<span class='l'>{(('기온·속도·경사·냉난방이 모두 같은 ' if all4 else '속도·냉난방이 같은 ') + f'{n_s}구간 · {n_t}트립') if sm else '유사 구간 없음'}</span></div>"
                 f"<div class='r'><span class='l'>예측 오차</span><span class='n'>{(f'{abs(diff):.0f}%' if sm else '−')}</span>"
                 + (f"<span class='l' style='color:#4a4c58'>유사 구간 실제가 예측보다 {'높음' if diff >= 0 else '낮음'}</span>" if sm else "") + "</div></div>")
            st.markdown(h, unsafe_allow_html=True)
