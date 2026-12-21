# 분석 계산 모음 (4페이지 공통): 1분 구간 표(10_구간)로 계절별 Ridge 모델(속도대×냉난방 + 출발 5분)을 다시 맞추고,
# 요인별 실측 평균·조건을 맞춘 평균·교차표·분포·상호작용·표본 부족·이탈 트립 근거를 계산함 (결과는 캐시)
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold

from common import T, TEMP_LABEL

HERE = Path(__file__).resolve().parent
EXTRA = HERE / "extra" / "트립_초단위지표.csv"
ALPHAS = [0.1, 0.3, 1, 3, 10, 30, 100]
N_SPLITS = 5
# 기준 칸(맨 앞) = 더미에서 빠지는 칸 (노트북 11_머신러닝과 같은 순서)
LV = {
    "겨울": {"외기온 단계": ["3 초과~5 이하", "3 이하", "5 초과"], "속도대": ["30~60", "30 미만", "60 이상"],
             "경사 단계": ["평지", "내리막", "오르막"], "냉난방 단계": ["낮음 (1.0 이하)", "보통 (1.0~1.7)", "높음 (1.7 초과)"]},
    "여름": {"외기온 단계": ["20 초과~25 이하", "20 이하", "25 초과"], "속도대": ["30~60", "30 미만", "60 이상"],
             "경사 단계": ["평지", "내리막", "오르막"], "냉난방 단계": ["낮음 (0.2 이하)", "보통 (0.2~0.6)", "높음 (0.6 초과)"]},
}
FEATS = ["외기온 단계", "속도대", "경사 단계", "냉난방 단계"]
HEAT_W = {"겨울": "히터", "여름": "에어컨"}

# 화면에 보이는 요인 (2페이지 탭 순서)
FACTORS = ["냉난방", "속도", "경사", "출발 후 시간", "출발 기온"]
COL = {"냉난방": "냉난방 단계", "속도": "속도대", "경사": "경사 단계", "출발 후 시간": "출발", "출발 기온": "외기온 단계"}


def order(season, f):
    """요인의 단계를 화면 순서(낮은 것 → 높은 것)로"""
    if f == "출발 후 시간":
        return ["5분 이내", "이후"]
    if f == "냉난방":
        return LV[season]["냉난방 단계"]
    if f == "속도":
        return ["30 미만", "30~60", "60 이상"]
    if f == "경사":
        return ["내리막", "평지", "오르막"]
    return [LV[season]["외기온 단계"][i] for i in (1, 0, 2)]


def base_level(season, f):
    """모델의 기준 칸 (비교 기준)"""
    return "이후" if f == "출발 후 시간" else LV[season][COL[f]][0]


def label(season, f, lv, unit=True):
    """단계 이름 (화면용)"""
    if f == "냉난방":
        name, rng = lv.split(" (")
        rng = rng.rstrip(")")
        rng = rng.replace(" 이하", " kW 이하").replace(" 초과", " kW 초과") if ("이하" in rng or "초과" in rng) else rng + " kW"
        return f"{HEAT_W[season]} {name}" + (f" ({rng})" if unit else "")
    if f == "속도":
        return {"30 미만": "정체", "30~60": "중속", "60 이상": "고속"}[lv] + (f" ({lv})" if unit else "")
    if f == "출발 기온":
        return TEMP_LABEL.get(lv, lv)
    if f == "출발 후 시간":   # 출발 직후 5분은 조건이 아니라 구간
        return {"5분 이내": "출발 5분 구간", "이후": "5분 이후 구간"}.get(lv, lv)
    return lv


def _X(d, season):
    X = {}
    for f in FEATS:
        for lv in LV[season][f][1:]:
            X[f"{f}={lv}"] = (d[f].to_numpy() == lv).astype(float)
    for la in LV[season]["속도대"][1:]:
        for lb in LV[season]["냉난방 단계"][1:]:
            X[f"속도대={la} × 냉난방 단계={lb}"] = ((d["속도대"].to_numpy() == la) & (d["냉난방 단계"].to_numpy() == lb)).astype(float)
    X["출발 후 5분 이내"] = (d["구간번호"].to_numpy() <= 5).astype(float)
    return pd.DataFrame(X)


def _alpha(d, season):
    X, y, w, g = _X(d, season), d["실제 소모율"].to_numpy(), d["이동 거리(km)"].to_numpy(), d["트립"].to_numpy()
    best = None
    for a in ALPHAS:
        err = [np.average(np.abs(y[te] - Ridge(alpha=a).fit(X.iloc[tr], y[tr], sample_weight=w[tr]).predict(X.iloc[te])), weights=w[te])
               for tr, te in GroupKFold(n_splits=4).split(X, groups=g)]
        if best is None or np.mean(err) < best[1]:
            best = (a, np.mean(err))
    return best[0]


@st.cache_data
def seg(_v=3):
    d = T["구간"].copy()
    d["출발"] = np.where(d["구간번호"] <= 5, "5분 이내", "이후")
    d["시간h"] = np.where(d["평균 속도(km/h)"] > 0.5, d["이동 거리(km)"] / d["평균 속도(km/h)"], 1 / 60)
    d["냉난방Wh"] = d["냉난방 전력(kW)"] * 1000 * d["시간h"]
    return d


@st.cache_data
def model(season, _v=3):
    """계절 전체로 학습한 모델 계수 + 5묶음 교차검증 계수 부호 일치 여부"""
    d = seg()
    d = d[d["계절"] == season].reset_index(drop=True)
    a = _alpha(d, season)
    X = _X(d, season)
    m = Ridge(alpha=a).fit(X, d["실제 소모율"], sample_weight=d["이동 거리(km)"])
    coef = pd.Series(m.coef_, index=X.columns)
    folds = []
    for tr, te in GroupKFold(n_splits=N_SPLITS).split(d, groups=d["트립"]):
        dt = d.iloc[tr].reset_index(drop=True)
        mf = Ridge(alpha=_alpha(dt, season)).fit(_X(dt, season), dt["실제 소모율"], sample_weight=dt["이동 거리(km)"])
        folds.append(pd.Series(mf.coef_, index=X.columns))
    fc = pd.concat(folds, axis=1)
    agree = fc.apply(lambda r: np.sign(r).nunique() == 1, axis=1)
    return {"alpha": a, "coef": coef, "agree": agree, "intercept": m.intercept_, "m": m}


def predict(season, d):
    mo = model(season)
    return mo["m"].predict(_X(d, season)[mo["coef"].index])


def _set(d, f, lv):
    d = d.copy()
    if f == "출발 후 시간":
        d["구간번호"] = 1 if lv == "5분 이내" else 99
        d["출발"] = lv
    else:
        d[COL[f]] = lv
    return d


def _wavg(d):
    return d["실제 에너지(Wh)"].sum() / d["이동 거리(km)"].sum() if len(d) else np.nan


@st.cache_data
def levels(season, _v=3):
    """요인 × 단계: 실측 평균, 조건을 맞춘 평균(다른 요인 구성은 그대로 두고 이 요인만 그 단계로 바꾼 예측의 거리 가중 평균),
    모델 효과(주효과 계수), 부호 일치, 구간·트립 수, 평균 속도·냉난방·외기온"""
    d = seg()
    d = d[d["계절"] == season].reset_index(drop=True)
    w = d["이동 거리(km)"]
    mo = model(season)
    avg = _wavg(d)
    rows = []
    for f in FACTORS:
        for lv in order(season, f):
            g = d[d[COL[f]] == lv]
            adj = float(np.average(predict(season, _set(d, f, lv)), weights=w))
            if lv == base_level(season, f):
                eff, ok = 0.0, None
            else:
                key = "출발 후 5분 이내" if f == "출발 후 시간" else f"{COL[f]}={lv}"
                eff, ok = float(mo["coef"][key]), bool(mo["agree"][key])
            rows.append({"요인": f, "단계": lv, "이름": label(season, f, lv), "실측": _wavg(g), "맞춘": adj,
                         "대비%": (_wavg(g) / avg - 1) * 100, "효과": eff, "일치": ok, "기준": lv == base_level(season, f),
                         "구간": len(g), "트립": g["트립"].nunique(), "속도": g["이동 거리(km)"].sum() / g["시간h"].sum(),
                         "냉난방kW": g["냉난방Wh"].sum() / 1000 / g["시간h"].sum(), "외기온": g["외기온(°C)"].mean(),
                         "거리": g["이동 거리(km)"].sum()})
    t = pd.DataFrame(rows)
    return t, avg


@st.cache_data
def ranking(season, _v=3):
    """요인별 영향 크기 = 조건을 맞춘 평균의 최대 − 최소 (단순 비교 = 실측 평균의 최대 − 최소)"""
    t, avg = levels(season)
    out = []
    for f in FACTORS:
        g = t[t["요인"] == f]
        lo, hi = g.loc[g["맞춘"].idxmin()], g.loc[g["맞춘"].idxmax()]
        out.append({"요인": f, "차이": hi["맞춘"] - lo["맞춘"], "단순": g["실측"].max() - g["실측"].min(),
                    "낮은": lo["이름"].split(" (")[0], "낮은값": lo["맞춘"], "높은": hi["이름"].split(" (")[0], "높은값": hi["맞춘"]})
    r = pd.DataFrame(out).sort_values("차이", ascending=False).reset_index(drop=True)
    r["비율"] = r["차이"] / avg * 100
    return r


def interactions(season):
    mo = model(season)
    out = []
    for la in ["30 미만", "60 이상"]:
        for lb in LV[season]["냉난방 단계"][1:]:
            k = f"속도대={la} × 냉난방 단계={lb}"
            out.append((f"{label(season, '속도', la, False)} × {HEAT_W[season]} {lb.split(' (')[0]}", float(mo["coef"][k]), bool(mo["agree"][k])))
    return out


def cross(season, f):
    """이 요인의 단계(행) × 다른 요인의 단계(열): 실측 평균과 구간 수"""
    d = seg()
    d = d[d["계절"] == season]
    groups = []
    for o in FACTORS:
        if o == f:
            continue
        cols = []
        for lv2 in order(season, o):
            cells = []
            for lv in order(season, f):
                g = d[(d[COL[f]] == lv) & (d[COL[o]] == lv2)]
                cells.append((_wavg(g), len(g), g["트립"].nunique()))
            cols.append((label(season, o, lv2, False) if o != "냉난방" else lv2.split(" (")[0], cells))
        groups.append((o, cols))
    return groups


def dist(season, f):
    d = seg()
    d = d[d["계절"] == season]
    return [(label(season, f, lv), d.loc[d[COL[f]] == lv, "실제 소모율"].quantile([.1, .25, .5, .75, .9]).to_numpy()) for lv in order(season, f)]


@st.cache_data
def start_split(season, _v=3):
    """같은 1 km: 출발 5분 vs 이후의 주행·냉난방 Wh/km, 냉난방 에너지 비중, 출발 5분 집중도"""
    d = seg()
    d = d[d["계절"] == season]
    out = {}
    for k in ["5분 이내", "이후"]:
        g = d[d["출발"] == k]
        km = g["이동 거리(km)"].sum()
        out[k] = {"합계": g["실제 에너지(Wh)"].sum() / km, "냉난방": g["냉난방Wh"].sum() / km}
        out[k]["주행"] = out[k]["합계"] - out[k]["냉난방"]
    share = d["냉난방Wh"].sum() / d["실제 에너지(Wh)"].sum() * 100
    conc = d.loc[d["출발"] == "5분 이내", "냉난방Wh"].sum() / d["냉난방Wh"].sum() * 100
    return out, share, conc


def composition(season):
    """1번 소모 에너지 구성비: 출발 5분/이후 Wh/km(주행·냉난방·합계), 전체 소모 중 냉난방 비중(%), 냉난방 에너지 중 출발 5분 몫(%)"""
    km, share, conc = start_split(season)
    return {"km": km, "냉난방%": share, "출발5분몫%": conc}


def cross2(season, f, facs):
    """이 요인의 단계(행) × 다른 요인의 단계(열): (실측 평균 Wh/km, 구간 수, 트립 수). facs = 열로 쓸 요인 순서"""
    d = seg()
    d = d[d["계절"] == season]
    out = {}
    for o in facs:
        if o == f:
            continue
        for lv2 in order(season, o):
            for lv in order(season, f):
                g = d[(d[COL[f]] == lv) & (d[COL[o]] == lv2)]
                out[(lv, o, lv2)] = (_wavg(g), len(g), g["트립"].nunique())
    return out


@st.cache_data
def heat_by_minute(_v=3):
    d = seg()
    out = {}
    for s in ["겨울", "여름"]:
        g = d[d["계절"] == s]
        m = g.groupby("구간번호").agg(kw=("냉난방 전력(kW)", "mean"), n=("트립", "nunique"))
        out[s] = (m[m["n"] >= 5], g["트립"].nunique(), g["냉난방Wh"].sum() / 1000 / g["시간h"].sum())
    return out


# ---------------- 3페이지: 표본 부족 ----------------
N_HI, T_HI = 30, 5


@st.cache_data
def sample_grid(season, _v=3):
    """기온 × 속도 × 경사 27조합: 구간 수, 트립 수, 냉난방 3단계 중 자료가 없는 칸 수"""
    d = seg()
    d = d[d["계절"] == season]
    rows = []
    for t_, sp, sl in product(order(season, "출발 기온"), order(season, "속도"), order(season, "경사")):
        g = d[(d["외기온 단계"] == t_) & (d["속도대"] == sp) & (d["경사 단계"] == sl)]
        empty = sum(1 for h in LV[season]["냉난방 단계"] if (g["냉난방 단계"] == h).sum() == 0)
        rows.append({"기온": t_, "속도": sp, "경사": sl, "구간": len(g), "트립": g["트립"].nunique(), "빈칸": empty,
                     "충분": len(g) >= N_HI and g["트립"].nunique() >= T_HI})
    return pd.DataFrame(rows)


# ---------------- 3페이지: 이탈 트립 ----------------
@st.cache_data
def trip_table(_v=3):
    """트립별 조건 (환경 요인 설명 여부 판단용): 1분 구간 표 + 관리도 + 초 단위 지표"""
    d = seg()
    g = d.groupby("트립")
    km = g["이동 거리(km)"].sum()
    def share(mask):
        return (d.loc[mask].groupby("트립")["이동 거리(km)"].sum().reindex(km.index).fillna(0) / km * 100)
    t = pd.DataFrame({"계절": g["계절"].first(), "거리": km,
                      "평균 속도": (d["평균 속도(km/h)"] * d["이동 거리(km)"]).groupby(d["트립"]).sum() / km, "냉난방": g["냉난방Wh"].sum() / 1000 / g["시간h"].sum(),
                      "외기온": g["외기온(°C)"].first(), "정체 비중": share(d["속도대"] == "30 미만"),
                      "고속 비중": share(d["속도대"] == "60 이상"), "출발 5분 비중": share(d["출발"] == "5분 이내"),
                      "구간 수": g.size()})
    mg = T["관리도"].set_index("트립")
    t["출발 배터리"] = mg["출발 배터리(°C)"]
    if EXTRA.exists():
        ex = pd.read_csv(EXTRA, encoding="utf-8-sig")
        ex["트립"] = ex["트립"].str.replace("A30+31", "A30_31", regex=False)   # 구간 표의 트립 이름과 맞춤
        t["90 km/h 초과 비중"] = ex.set_index("트립")["90 km/h 초과 비중(%)"]
    return t


# 3번 이탈 트립 '원인 후보 / 요인 비교' (2026-12-21 아티팩트 기준): (열, 화면 이름, 표시 형식, 낮을 때 이름, 높을 때 이름)
CAUSE2 = [("거리", "거리", "{:.1f} km", "짧은 트립", "긴 트립"), ("평균 속도", "평균 속도", "{:.0f} km/h", "저속", "고속"),
          ("냉난방", "냉난방 전력", "{:.2f} kW", "냉난방 약함", "냉난방 셈"), ("외기온", "외기온", "{:.1f}°C", "추운 날", "따뜻한 날"),
          ("출발 배터리", "출발 배터리 온도", "{:.0f}°C", "배터리 차가움", "배터리 미리 데워짐"),
          ("정체 비중", "30 km/h 미만 비중", "{:.0f}%", "30 km/h 미만 적음", "30 km/h 미만 많음"),
          ("90 km/h 초과 비중", "90 km/h 초과 비중", "{:.0f}%", "90 km/h 초과 적음", "90 km/h 초과 많음"),
          ("출발 5분 비중", "출발 5분 비중", "{:.0f}%", "출발 직후 비중 작음", "출발 직후 비중 큼")]


def cause_rows(trip):
    """선택 트립의 8개 요인: (화면 이름, 이 트립 값, 계절 평균, z) · z = (트립 − 계절 평균) ÷ 계절 표준편차"""
    t = trip_table()
    r = t.loc[trip]
    s = t[t["계절"] == r["계절"]]
    out = []
    for c, nm, fmt, lo, hi in CAUSE2:
        if c not in t or pd.isna(r[c]):
            continue
        sd = s[c].std()
        out.append({"열": c, "이름": nm, "값": fmt.format(r[c]), "평균": fmt.format(s[c].mean()), "z": (r[c] - s[c].mean()) / sd if sd else 0,
                    "낮음": lo, "높음": hi})
    return out


def art_causes(trip, k=1.5):
    """계절 평균에서 1.5 표준편차 이상 벗어난 요인 (큰 순 최대 3개, 90 km/h 초과가 있으면 평균 속도는 뺌) → 하나라도 있으면 '환경 요인으로 설명됨'"""
    rows = [x for x in cause_rows(trip) if abs(x["z"]) >= k]
    rows.sort(key=lambda x: -abs(x["z"]))
    if any(x["열"] == "90 km/h 초과 비중" for x in rows):
        rows = [x for x in rows if x["열"] != "평균 속도"]
    return [f"{x['높음'] if x['z'] > 0 else x['낮음']} ({x['값']})" for x in rows[:3]]


@st.cache_data
def minute_temps(_v=1):
    """1분 구간별 배터리·실내·외기 온도 (tools/make_temp.py가 만든 표)"""
    p = HERE / "extra" / "트립_분단위온도.csv"
    return pd.read_csv(p, encoding="utf-8-sig") if p.exists() else None


# (열, 단위, 높을 때 이름, 낮을 때 이름, 소수 자리, 근거로 쓰는 방향: "both"/"hi"/"none")
CAUSE = [("거리", "km", "긴 트립", "짧은 트립", 1, "hi"), ("평균 속도", "km/h", "평균 속도 높음", "평균 속도 낮음", 0, "none"),
         ("냉난방", "kW", "냉난방 많이 씀", "냉난방 적게 씀", 2, "both"), ("외기온", "°C", "따뜻한 날", "추운 날", 1, "both"),
         ("출발 배터리", "°C", "배터리 미리 데워짐", "배터리 차가움", 0, "hi"), ("정체 비중", "%", "정체 많음", "정체 적음", 0, "hi"),
         ("90 km/h 초과 비중", "%", "고속 주행 많음", "고속 주행 적음", 0, "hi"), ("출발 5분 비중", "%", "출발 직후 비중 큼", "출발 직후 비중 작음", 0, "hi")]


def causes(trip, k=1.5):
    """계절 평균에서 k 표준편차 이상 벗어난 조건 = 환경 요인 근거"""
    t = trip_table()
    r = t.loc[trip]
    s = t[t["계절"] == r["계절"]]
    out = []
    for c, u, hi, lo, dg, side in CAUSE:
        if c not in t or pd.isna(r[c]) or side == "none":
            continue
        z = (r[c] - s[c].mean()) / s[c].std()
        if z >= k or (side == "both" and z <= -k):
            out.append((hi if z > 0 else lo, f"{r[c]:.{dg}f}{'' if u == '%' else ' '}{u}", z))
    return out


def outliers(season):
    mg = T["관리도"]
    return mg[(mg["계절"] == season) & (mg["판정"] != "정상")].sort_values("판정")
