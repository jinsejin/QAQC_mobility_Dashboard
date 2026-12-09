"""노션 정리용 근거 그래프 만들기. 프로젝트 폴더의 EDA 안에서 실행: python make_figures.py"""
from pathlib import Path
import platform
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path.cwd().parent if Path.cwd().name == "EDA" else Path.cwd()
TRIPS = ROOT / "preprocessed" / "trips"
RAW = ROOT / "data" / "Measurement Data"
FIG = ROOT / "figures" / "notion"
FIG.mkdir(parents=True, exist_ok=True)
if platform.system() == "Windows":
    plt.rcParams["font.family"] = "Malgun Gothic"
else:
    try:
        import koreanize_matplotlib  # noqa
    except ImportError:
        pass
plt.rcParams["axes.unicode_minus"] = False
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#9c9c9c"


def clean(t):
    return pd.read_csv(TRIPS / f"Trip{t}_clean.csv", encoding="utf-8-sig")


def raw(t):
    d = pd.read_csv(RAW / f"Trip{t}.csv", sep=";", encoding="latin1")
    d.columns = [c.strip() for c in d.columns]
    return d


def runs(on):
    g = (on != on.shift()).cumsum()
    return g, on.groupby(g).transform("size")


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / name, dpi=120)
    plt.close(fig)
    print("saved", name)


# F1 계절별 전비 (트립 1개 = 1점)
rows = []
for f in sorted(TRIPS.glob("Trip*_clean.csv")):
    d = pd.read_csv(f, encoding="utf-8-sig", usecols=["Trip", "Velocity [km/h]", "Battery Voltage [V]", "Battery Current [A]"])
    km = (d["Velocity [km/h]"] / 36000).sum()
    wh = -(d["Battery Voltage [V]"] * d["Battery Current [A]"] * 0.1).sum() / 3600
    rows.append({"Trip": d["Trip"][0], "season": d["Trip"][0][4], "whkm": wh / km})
s = pd.DataFrame(rows)
fig, ax = plt.subplots(figsize=(6, 4))
rng = np.random.default_rng(0)
for i, (k, c, lab) in enumerate([("A", ORANGE, "여름 A"), ("B", BLUE, "겨울 B")]):
    y = s[s.season == k].whkm
    ax.scatter(i + rng.uniform(-0.12, 0.12, len(y)), y, color=c, s=28, edgecolor="white")
    ax.hlines(y.median(), i - 0.25, i + 0.25, color="black", lw=2)
    ax.text(i + 0.28, y.median(), f"중앙값 {y.median():.0f}", va="center", fontsize=9)
ax.set_xticks([0, 1], [f"여름 A (n={(s.season=='A').sum()})", f"겨울 B (n={(s.season=='B').sum()})"])
ax.set_ylabel("전비 [Wh/km]")
ax.set_title("트립별 전비: 겨울이 여름보다 약 40% 높음")
ax.grid(alpha=0.3, axis="y")
save(fig, "F1_season_wh_km.png")

# F5 질문 A 민감도 (평균 차이와 95% CI)
tests = ROOT / "outputs" / "eda" / "eda_qA_tests.csv"
if tests.exists():
    t = pd.read_csv(tests, encoding="utf-8-sig").iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    y = np.arange(len(t))
    ax.errorbar(t["평균 차이 [%p/분]"], y, xerr=[t["평균 차이 [%p/분]"] - t["95% CI 하한"], t["95% CI 상한"] - t["평균 차이 [%p/분]"]],
                fmt="o", color=BLUE, ecolor=GRAY, capsize=3)
    ax.axvline(0, color="black", lw=1)
    ax.set_yticks(y, [f"{a} (n={n})" for a, n in zip(t["분석"], t["사용 트립"])], fontsize=8)
    ax.set_xlabel("고공조 - 저공조 SoC 소모율 차이 [%p/분] (점=평균, 선=95% 신뢰구간)")
    ax.set_title("질문 A: 기준을 바꿔도 차이는 대부분 0보다 큼")
    ax.grid(alpha=0.3, axis="x")
    save(fig, "F5_qA_sensitivity.png")

# Q1·Q2 히터 판별 (원본 12개 트립)
LIN12 = ["A01", "A02"] + [f"A{i}" for i in range(23, 33)]
rr, perf = [], []
raws = {k: raw(k) for k in LIN12}
for k, d in raws.items():
    can = d["Heating Power CAN [kW]"]
    truth = (d["Heating Power LIN [W]"] > 0) | (d["Heater Current [A]"] > 0)
    g, _ = runs(can > 0)
    for _, idx in d[can > 0].groupby(g[can > 0]).groups.items():
        rr.append({"dur": len(idx) / 10, "real": truth[idx].mean() > 0.5, "max552": round(can[idx].max(), 2) == 5.52})
rr = pd.DataFrame(rr)
fig, ax = plt.subplots(figsize=(7, 4))
bins = np.logspace(-1, 3.3, 30)
ax.hist(rr[~rr.real].dur, bins=bins, color=GRAY, label=f"가짜 튐 (LIN·전류 0), {(~rr.real).sum()}개", edgecolor="white")
ax.hist(rr[rr.real].dur, bins=bins, color=ORANGE, alpha=0.85, label=f"실제 가동 (LIN·전류 > 0), {rr.real.sum()}개", edgecolor="white")
ax.axvline(10, color="black", ls="--", lw=1)
ax.text(11, ax.get_ylim()[1] * 0.85, "10초", fontsize=9)
ax.set_xscale("log")
ax.set_xticks([0.1, 1, 10, 100, 1000], ["0.1", "1", "10", "100", "1000"])
ax.set_xlabel("CAN > 0 이 이어진 시간 [초] (로그 눈금)")
ax.set_ylabel("구간 수")
ax.set_title("히터 CAN 구간 길이: 가짜 튐은 모두 10초 미만 (12개 트립)")
ax.legend(frameon=False, fontsize=8)
save(fig, "Q1_heater_run_duration.png")

for n in [0.1, 2, 3, 5, 10, 15, 20, 30]:
    tp = fp = fn = 0
    for d in raws.values():
        truth = (d["Heating Power LIN [W]"] > 0) | (d["Heater Current [A]"] > 0)
        on = d["Heating Power CAN [kW]"] > 0
        _, size = runs(on)
        pred = on & (size >= n * 10)
        tp += (pred & truth).sum(); fp += (pred & ~truth).sum(); fn += (~pred & truth).sum()
    perf.append({"N": n, "precision": tp / (tp + fp), "recall": tp / (tp + fn)})
perf = pd.DataFrame(perf)
fig, ax = plt.subplots(figsize=(6.5, 4))
ax.plot(perf.N, perf.precision, "o-", color=BLUE, lw=2, label="정밀도 (켜졌다고 본 것 중 실제 가동)")
ax.plot(perf.N, perf.recall, "o-", color=ORANGE, lw=2, label="재현율 (실제 가동 중 잡아낸 것)")
ax.axvline(10, color="black", ls="--", lw=1)
ax.set_xlabel("N [초]: CAN > 0 이 N초 이상 이어지면 히터 사용")
ax.set_ylabel("비율")
ax.set_ylim(0.8, 1.01)
ax.set_title("N 후보별 성능: 10초에서 정밀도 0.99, 재현율 0.97")
ax.legend(frameon=False, fontsize=8)
ax.grid(alpha=0.3)
save(fig, "Q2_heater_N_choice.png")

# Q3 A18 vs A20
fig, axes = plt.subplots(3, 2, figsize=(11, 7), sharex="col")
for j, k in enumerate(["A18", "A20"]):
    d = clean(k)
    x = d["Time [s]"] / 60
    axes[0, j].plot(x, d["Heating Power CAN [kW]"], color=ORANGE, lw=0.8)
    axes[0, j].set_ylabel("난방 CAN [kW]")
    axes[1, j].plot(x, d["Heat Exchanger Temperature [°C]"], color=BLUE, lw=0.8)
    axes[1, j].set_ylabel("열교환기 [°C]")
    axes[2, j].plot(x, d["Cabin Temperature Sensor [°C]"], color=BLUE, lw=0.8)
    axes[2, j].set_ylabel("실내 [°C]")
    axes[2, j].set_xlabel("시간 [분]")
    axes[0, j].set_title(f"Trip{k} (평균 외기온 {d['Ambient Temperature [°C]'].mean():.1f}°C)")
    for a in axes[:, j]:
        a.grid(alpha=0.3)
fig.suptitle("A18: CAN이 0.44 kW에 붙어 있고 열교환기가 식음 (오류 의심) / A20: 열교환기·실내가 데워짐 (실제 난방)")
save(fig, "Q3_A18_vs_A20.png")

# Q4 정차 중 HVAC > 배터리 전력 비율 (A 트립)
rows = []
for f in sorted(TRIPS.glob("TripA*_clean.csv")):
    d = pd.read_csv(f, encoding="utf-8-sig")
    bat = -(d["Battery Voltage [V]"] * d["Battery Current [A]"]) / 1000
    hv = d["HVAC Power [kW]"]
    m = (d["Velocity [km/h]"] < 1) & (hv > 0)
    if m.sum() >= 200:
        rows.append({"Trip": d["Trip"][0].replace("Trip", ""), "pct": ((hv - bat)[m] > 0.5).mean() * 100})
q4 = pd.DataFrame(rows).sort_values("pct")
fig, ax = plt.subplots(figsize=(7, 6))
colors = [ORANGE if t in ["A03", "A05", "A06", "A13"] else BLUE for t in q4.Trip]
ax.barh(q4.Trip, q4.pct, color=colors)
ax.set_xlabel("정차 중 공조 전력 > 배터리 전력 + 0.5 kW 인 시간 비율 [%]")
ax.set_title("정차 중 점검: A03·A05·A06·A13만 81~100%\n(정차+공조 20초 이상인 A 트립)")
ax.grid(alpha=0.3, axis="x")
save(fig, "Q4_stop_hvac_vs_battery.png")

# Q5 B02 0~300 s
d = clean("B02")
d = d[d["Time [s]"] <= 300]
x = d["Time [s]"]
fig, axes = plt.subplots(4, 1, figsize=(9, 8), sharex=True)
for a, (c, lab) in zip(axes, [("Velocity [km/h]", "속도 [km/h]"), ("Battery Current [A]", "전류 [A]"),
                               ("Heating Power CAN [kW]", "난방 CAN [kW]"), ("Elevation [m]", "고도 [m]")]):
    a.plot(x, d[c], color=BLUE, lw=1)
    a.axvspan(0, 199.1, color=ORANGE, alpha=0.12)
    a.axvline(199.15, color="black", ls="--", lw=1)
    a.set_ylabel(lab)
    a.grid(alpha=0.3)
axes[-1].set_xlabel("시간 [초]")
axes[0].set_title("B02: 약 39~199초가 직선으로 채워지고 199.2초에 모든 값이 한 번에 끊김 (주황=0~199.1초)")
save(fig, "Q5_B02_interpolated_segment.png")

# Q6 A04 고도
fig, ax = plt.subplots(figsize=(8, 3.5))
for k, c in [("A04", ORANGE), ("A03", BLUE)]:
    d = clean(k)
    ax.plot(d["Time [s]"] / 60, d["Elevation [m]"], color=c, lw=1.5, label=f"Trip{k}")
ax.set_xlabel("시간 [분]")
ax.set_ylabel("고도 [m]")
ax.set_title("A04: 10.7 km 주행 내내 고도 582 m 한 값 (비교: 같은 날 A03)")
ax.legend(frameon=False)
ax.grid(alpha=0.3)
save(fig, "Q6_A04_elevation.png")

# Q7 Coolant Temperature Inlet
d = clean("B01")
fig, axes = plt.subplots(1, 2, figsize=(11, 4))
axes[0].scatter(d["Coolant Temperature Heatercore [°C]"][::20], d["Coolant Temperature Inlet [°C]"][::20], s=4, color=BLUE)
axes[0].plot([0, 70], [0, 70], color="black", lw=1)
axes[0].set_xlabel("Coolant Temperature Heatercore [°C]")
axes[0].set_ylabel("Coolant Temperature Inlet [°C]")
axes[0].set_title("TripB01: 두 열이 거의 대각선 위")
cols = ["Coolant Temperature Heatercore [°C]", "Temperature Coolant Heater Inlet [°C]", "Temperature Heat Exchanger Outlet [°C]",
        "Heat Exchanger Temperature [°C]", "Temperature Coolant Heater Outlet [°C]", "Cabin Temperature Sensor [°C]",
        "Ambient Temperature [°C]", "Battery Temperature [°C]"]
med = {c: [] for c in cols}
for f in sorted(TRIPS.glob("TripB*_clean.csv")):
    b = pd.read_csv(f, encoding="utf-8-sig", usecols=["Coolant Temperature Inlet [°C]"] + cols)
    for c in cols:
        med[c].append(b["Coolant Temperature Inlet [°C]"].corr(b[c]))
m = pd.Series({c.replace(" [°C]", ""): np.nanmedian(v) for c, v in med.items()}).sort_values()
axes[1].barh(m.index, m.values, color=[BLUE if v > 0.5 else GRAY for v in m.values])
axes[1].set_xlabel("Coolant Temperature Inlet과의 상관 (B 38개 트립 중앙값)")
axes[1].set_title("히터 냉각수 온도들과 0.95~0.99, 배터리·외기온과는 0 근처")
axes[1].tick_params(axis="y", labelsize=8)
save(fig, "Q7_coolant_inlet.png")
