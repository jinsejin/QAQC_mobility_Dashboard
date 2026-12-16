# 4 다음 시험 계획: 1~3페이지 결과를 근거로 "다음에 어떤 조건을 시험할지" 정하는 페이지
# 새 모델 없음. 3페이지와 같은 파일을 씀
#   10_구간_예측이탈_SoC.csv: 1분 구간마다 실제 에너지, 8단계 모델 예측 에너지(그 트립을 빼고 학습한 교차검증 값), 냉난방 전력
#   9_관리도_트립별.csv: 3페이지 관리도의 트립별 판정(정상/주의/이상)
# 네 가지 추천
#   ① 자료가 부족한 조건: 두 조건을 겹친 칸이 30구간·5트립(높은 신뢰 기준) 미만
#   ② 예측이 잘 안 맞는 조건: 자료는 10구간·3트립 이상인데, 같은 조건 구간을 모아 보니 예측과 실제가 20% 넘게 다름
#      (20% = 모델 성공 기준 3 "칸별 예측과 실제 평균의 차이 20% 이내"와 같은 값)
#   ③ 냉난방 설정을 나눠 볼 조건: 냉난방 에너지 ÷ 전체 에너지 ≥ 20%
#   ④ 3페이지에서 벗어난 트립: 관리도 판정이 주의(±2σ)·이상(±3σ)인 트립의 조건으로 다시 시험
import itertools

import pandas as pd
import streamlit as st

from common import HEAT, S, SPEED_LABEL, SPEED_WORD, T, TEMP_LABEL, md, pick, seg_all, short

N_HI, T_HI = 30, 5        # 높은 신뢰: 30구간·5트립
N_MID, T_MID = 10, 3      # 보통 신뢰: 10구간·3트립
BIAS_LIM = 20.0           # 예측과 실제 차이 20% 초과 → 다시 시험
SHARE_LIM = 20.0          # 냉난방 몫 20% 이상 → 냉난방 설정을 나눠 시험
TOP = 4
FAC = ["외기온 단계", "속도대", "경사 단계", "냉난방 단계"]


def _name(season, col, v):
    if col == "외기온 단계":
        return f"기온 {TEMP_LABEL[v]}"
    if col == "속도대":
        return f"{SPEED_WORD[v]}({SPEED_LABEL[v]})"
    if col == "경사 단계":
        return v
    return f"{HEAT[season]} {v.split(' ')[0]}"


@st.cache_data
def plan(season):
    g = seg_all[seg_all["계절"] == season].copy()
    g["출발"] = g["출발 후 5분 이내"].astype(str).str.lower().eq("true")
    # ① 두 조건 겹친 칸의 자료 수
    fill = []
    for a, b in itertools.combinations(FAC, 2):
        for (x, y), h in g.groupby([a, b]):
            n, t = len(h), h["트립"].nunique()
            if n < N_HI or t < T_HI:
                fill.append(dict(조건=f"{_name(season, a, x)} + {_name(season, b, y)}", n=n, t=t,
                                 부족=max(N_HI - n, 0) / N_HI + max(T_HI - t, 0) / T_HI))
    fill = pd.DataFrame(fill).sort_values(["부족", "t", "n"], ascending=[False, True, True])
    full = T["8단계"][T["8단계"]["계절"] == season]
    n0 = int((full["학습 구간수"] == 0).sum())
    nlow = int(((full["학습 구간수"] < N_HI) | (full["학습 트립수"] < T_HI)).sum())
    # ② 필터 한 조합(네 조건이 모두 같은 1분 구간)을 모아 실제 vs 예측 비교
    chk = []
    for key, h in g.groupby(FAC):
        n, t = len(h), h["트립"].nunique()
        if n >= N_MID and t >= T_MID:
            km = h["이동 거리(km)"].sum()
            real, pred = h["실제 에너지(Wh)"].sum() / km, h["예측 에너지(Wh)"].sum() / km
            bi = (pred - real) / real * 100
            if abs(bi) > BIAS_LIM:
                chk.append(dict(key=key, 조건=" + ".join(_name(season, c_, v_) for c_, v_ in zip(FAC, key)),
                                n=n, t=t, bias=bi, real=real, pred=pred))
    chk = pd.DataFrame(chk, columns=["key", "조건", "n", "t", "bias", "real", "pred"])
    chk = chk.reindex(chk["bias"].abs().sort_values(ascending=False).index)
    # ③ 냉난방 몫 (1분 구간이라 냉난방 Wh = kW × 1000 ÷ 60)
    g["냉난방Wh"] = g["냉난방 전력(kW)"] * 1000 / 60
    sp = []
    for (st_, v), h in g.groupby(["출발", "속도대"]):
        n, t = len(h), h["트립"].nunique()
        if n >= N_MID and t >= T_MID:
            sp.append(dict(조건=("출발 후 5분" if st_ else "출발 5분 이후") + f" · {_name(season, '속도대', v)}", n=n, t=t,
                           share=round(h["냉난방Wh"].sum() / h["실제 에너지(Wh)"].sum() * 100, 1),
                           hv=h["냉난방Wh"].sum() / h["이동 거리(km)"].sum(),
                           tot=h["실제 에너지(Wh)"].sum() / h["이동 거리(km)"].sum(), kw=h["냉난방 전력(kW)"].mean(), start=st_))
    sp = pd.DataFrame(sp, columns=["조건", "n", "t", "share", "hv", "tot", "kw", "start"]).sort_values("share", ascending=False)
    best = sp.iloc[0] if len(sp) else None
    sp = sp[sp["share"] >= SHARE_LIM]
    mins = g[g["구간번호"] <= 6].groupby("구간번호").apply(
        lambda h: h["냉난방Wh"].sum() / h["실제 에너지(Wh)"].sum() * 100, include_groups=False)
    return fill, n0, nlow, len(full), chk, sp, mins, best


def _pick(season, key):   # ②의 조합을 2페이지 조건에 넣고 이동
    t_, sp_, sl_, lv_ = key
    pick(season, t_, sp_, sl_, lv_.split(" ")[0])


def _item(title, why, n, t, extra=""):
    return (f"<div class='tp'><div class='tpt'>{md(title)}</div><div class='tpw'>{md(why)}</div>{extra}"
            f"<div class='tpn'>현재 {n}구간 · {t}트립</div></div>")


def _head(st_, no, title, sub, color, src, rule, goal):
    st_.markdown(f"<div class='tph' style='border-color:{color}'>{no} {title} <small>{sub}</small></div>"
                 f"<div class='tps'><b>어디서</b> {md(src)}<br><b>고른 기준</b> {md(rule)}</div>"
                 f"<div class='tpe'><b>다음 시험</b> {md(goal)}</div>", unsafe_allow_html=True)


def _trip_action(r):
    """3페이지 판정 트립 → 다음 시험 제안 (트립 특성으로 이유를 붙임)"""
    why = []
    if r["거리(km)"] < 5:
        why.append(f"{r['거리(km)']:.1f} km짜리 짧은 트립이라 출발 직후 영향이 커서")
    if r["평균 속도(km/h)"] >= 90:
        why.append(f"평균 {r['평균 속도(km/h)']:.0f} km/h 고속 위주라 (90 km/h 이상은 예측이 약함)")
    if not why:
        why.append(f"기온 {r['외기온(°C)']:.0f}°C · 평균 {r['평균 속도(km/h)']:.0f} km/h · 냉난방 {r['냉난방(kW)']:.1f} kW 조건에서")
    act = ("같은 조건으로 더 길게(10 km 이상) 다시 달려 확인" if r["거리(km)"] < 5 else
           "90 km/h 이상 고속 조건을 따로 시험해 자료를 늘림" if r["평균 속도(km/h)"] >= 90 else
           "같은 경로·조건으로 다시 달려 재현되는지 확인, 재현되면 차량·설정 점검")
    return " · ".join(why), act


def render(season, tag):
    fill, n0, nlow, nall, chk, sp, mins, best = plan(season)
    mg = T["관리도"][T["관리도"]["계절"] == season]
    out = mg[mg["판정"] != "정상"].assign(_o=lambda d: d["판정"].map({"이상": 0, "주의": 1})).sort_values("_o")
    st.markdown("<div class='sec'>다음 시험 계획</div>"
                "<div class='step'>1~3페이지에서 본 결과를 근거로, 다음 시험에서 <b>어떤 조건을 채우고 무엇을 다시 확인할지</b> 정해요"
                + (" · 여름은 모델이 기준선보다 6%만 나아서 참고용" if season == "여름" else "") + "</div>", unsafe_allow_html=True)
    k = st.columns(4)
    for col, (lab, v, sub) in zip(k, [("자료가 부족한 조건", len(fill), "두 조건 조합 기준"),
                                       ("예측이 잘 안 맞는 조건", len(chk), f"예측과 실제 차이 {BIAS_LIM:.0f}% 초과"),
                                       ("냉난방 몫이 큰 조건", len(sp), f"냉난방 몫 {SHARE_LIM:.0f}% 이상"),
                                       ("벗어난 트립 (3페이지)", len(out), "관리도 주의·이상")]):
        col.markdown(f"<div class='kpi' style='height:104px'><div class='lab'>{lab}</div><div class='big'>{v}<span class='unit'>개</span></div>"
                     f"<div class='sub'>{sub}</div></div>", unsafe_allow_html=True)
    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)

    A, B = st.columns(2, gap="medium")
    with A.container(border=True, key="tp1"):
        _head(st, "①", "자료가 부족한 조건", "채울 조건", "#4a6896",
              "1분 구간 파일(3페이지와 같은 파일)에서 두 조건을 겹쳐 구간 수·트립 수를 셈",
              f"{N_HI}구간·{T_HI}트립 미만 (예측을 믿을 수 있는 높은 신뢰 기준)",
              f"이 조합이 나오는 경로·시간대로 달려 {N_HI}구간·{T_HI}트립을 채운 뒤 예측 오차를 다시 평가")
        st.markdown("".join(_item(r.조건, "자료가 적어 이 조건의 예측은 참고만 가능", r.n, r.t) for r in fill.head(TOP).itertuples())
                    + f"<div class='foot'>필터 한 조합(기온·속도·경사·냉난방) 기준으로는 {nall}개 중 {nlow}개가 "
                      f"{N_HI}구간·{T_HI}트립 미만, {n0}개는 자료 없음</div>", unsafe_allow_html=True)
    with B.container(border=True, key="tp2"):
        _head(st, "②", "예측이 잘 안 맞는 조건", "다시 시험할 조건", "#d23c3c",
              "1분 구간 파일. 구간마다 '실제 쓴 에너지'와 '모델 예측 에너지'가 있음. 예측은 그 트립을 빼고 학습한 모델이 낸 값이라, 처음 보는 주행을 맞히는 실력과 같음",
              f"필터 한 조합(기온·속도·경사·냉난방)이 같은 구간을 모아 실제 소모율과 예측 소모율을 비교. "
              f"자료가 {N_MID}구간·{T_MID}트립 이상인데 차이가 {BIAS_LIM:.0f}% 넘는 조합 ({BIAS_LIM:.0f}% = 모델 합격 기준)",
              "자료는 있는데 모델이 이 조건을 잘 모름 → 같은 조건으로 다시 달려 예측과 20% 이내로 맞는지 확인")
        if chk.empty:
            st.markdown(f"<div class='tpw'>차이가 {BIAS_LIM:.0f}% 넘는 조합이 없어요.</div>", unsafe_allow_html=True)
        for i, r in enumerate(chk.head(TOP).itertuples()):
            word = "적게" if r.bias < 0 else "많게"
            bar = (f"<div class='tpv'><span>실제 <b>{r.real:.0f}</b></span><span>예측 <b>{r.pred:.0f}</b> Wh/km</span>"
                   f"<span style='color:#c0392b'>예측이 {abs(r.bias):.0f}% {word} 잡음</span></div>")
            x, y = st.columns([5, 1.4], vertical_alignment="center")
            x.markdown(_item(r.조건, ("모델이 실제보다 덜 쓸 거라 봄 → 이 조건에서 배터리를 더 쓴 이유(정체·워밍업 등)를 확인"
                                     if r.bias < 0 else "모델이 실제보다 더 쓸 거라 봄 → 실제로 덜 쓴 이유를 확인"), r.n, r.t, bar),
                       unsafe_allow_html=True)
            y.button("예측 보기", key=f"tpk_{season}_{i}", on_click=_pick, args=(season, r.key),
                     help="이 조건을 2페이지 예측 칸에 넣고 이동해요")
    C, D = st.columns(2, gap="medium")
    with C.container(border=True, key="tp3"):
        first = "".join(f"{int(k_)}분 {v:.0f}% · " for k_, v in mins.loc[1:5].items())[:-3]
        _head(st, "③", "냉난방 몫이 큰 조건", "설정을 나눠 시험할 조건", "#e0a100",
              "1분 구간 파일의 냉난방 전력(kW). 1분 동안 쓴 냉난방 에너지 = kW × 1분. 2페이지 '출발 후 경과 분별 냉난방 전력'과 같은 값",
              f"냉난방 에너지 ÷ 실제 전체 에너지가 {SHARE_LIM:.0f}% 이상인 칸 (출발 5분 전·후 × 속도대)",
              "이 칸은 냉난방 설정에 따라 소비가 크게 바뀜 → 목표 온도·단계를 바꿔 가며 같은 조건으로 시험해 냉난방 몫을 비교")
        st.markdown("".join(_item(r.조건, f"전체 {r.tot:.0f} Wh/km 중 냉난방 {r.hv:.0f} Wh/km (<b>{r.share:.0f}%</b>, 평균 {r.kw:.1f} kW)"
                                  + (" → 출발 직후를 1분 단위로 나눠 시험" if r.start else " → 냉난방 단계별로 나눠 시험"), r.n, r.t)
                            for r in sp.head(TOP).itertuples())
                    + ("" if len(sp) or best is None else
                       f"<div class='tpw'>냉난방이 {SHARE_LIM:.0f}% 이상인 칸이 없어 우선순위가 낮아요. "
                       f"가장 큰 칸은 {best['조건']}({best['share']:.1f}%)이에요.</div>")
                    + f"<div class='foot'>출발 후 분별 냉난방 몫: {first} → 출발 직후일수록 냉난방 몫이 큼</div>", unsafe_allow_html=True)
    with D.container(border=True, key="tp4"):
        _head(st, "④", "3페이지에서 벗어난 트립", "다시 달려 볼 트립", "#7a4fa0",
              "3페이지 관리도. 트립마다 (실제 − 예측) ÷ 예측(%)을 찍고, 평소 차이의 ±2σ 밖은 주의, ±3σ 밖은 이상",
              "판정이 주의·이상인 트립. 환경으로 설명되지 않는 차이라 원인을 따로 확인해야 함",
              "같은 경로·조건으로 다시 달려 차이가 재현되는지 확인. 재현되면 차량·설정 점검, 안 되면 그 트립의 일시적 요인")
        if out.empty:
            st.markdown("<div class='tpw'>벗어난 트립이 없어요.</div>", unsafe_allow_html=True)
        for r in out.to_dict("records"):
            why, act = _trip_action(r)
            word = "많이" if r["차이(%)"] > 0 else "적게"
            st.markdown(_item(f"{short(r['트립'])} · {r['판정'] if r['판정'] == '주의' else '이탈'} ({r['차이(%)']:+.0f}%)",
                              f"실제 {r['실제(Wh/km)']:.0f} / 예측 {r['예측(Wh/km)']:.0f} Wh/km로 예측보다 {word} 씀. {why}",
                              f"{r['거리(km)']:.1f} km", f"{r['시간(분)']:.0f}분",
                              f"<div class='tpv'><span>다음 시험: <b>{act}</b></span></div>").replace("현재 ", "").replace("구간 · ", " · ").replace("트립</div>", "</div>"),
                        unsafe_allow_html=True)
    st.markdown(f"<div class='foot'>모든 숫자는 학습에 쓴 {season} 트립의 1분 구간 기준. 구간 수·트립 수 기준(30구간·5트립 = 높은 신뢰, 10구간·3트립 = 보통 신뢰)은 문서 3, "
                f"20%는 모델 성공 기준 3과 같은 값. 고장 기록이 없어 '이상'이라 단정하지 않고 '다시 확인할 대상'으로 봐요.{tag}</div>",
                unsafe_allow_html=True)
