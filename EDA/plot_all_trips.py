"""모든 트립(69개)의 시계열 그래프 만들기. EDA 폴더에서 실행: python plot_all_trips.py

eda.ipynb의 plot_trip()과 같은 5단 그래프(속도·전류·SoC·공조 전력·배터리 온도)에
두 가지를 더한다.
- 공조 패널: 'CAN > 0 이 10초 이상'(히터 사용 기준, post_eda_checks E9)인 구간을 주황 음영으로 표시.
  10초 미만의 짧은 튐은 원래 선으로만 남는다.
- 제목: 품질 점검에서 표시한 트립이면 그 내용을 붙인다.
결과: figures/eda/timeseries_all/timeseries_TripXXX.png (트립 1개 = 그림 1장)
"""
from pathlib import Path
import platform
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path.cwd().parent if Path.cwd().name == "EDA" else Path.cwd()
TRIPS = ROOT / "preprocessed" / "trips"
FIG = ROOT / "figures" / "eda" / "timeseries_all"
FIG.mkdir(parents=True, exist_ok=True)
if platform.system() == "Windows":
    plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False
BLUE, ORANGE = "#257de0", "#f47230"
HEATER_MIN_S = 10  # 히터 사용 기준 N (초)

NOTES = {
    "TripA03": "난방 CAN 오류(정차 중 배터리 전력보다 큼)",
    "TripA05": "난방 CAN 오류(정차 중 배터리 전력보다 큼)",
    "TripA06": "난방 CAN 오류(5.32 kW 고정)",
    "TripA13": "난방 CAN 오류(정차 중 배터리 전력보다 큼)",
    "TripA18": "난방 CAN 오류 의심(0.44 kW 고정)",
    "TripA04": "고도 582 m 고정",
    "TripB02": "0~199.1초 직선 보간 의심·고출력·고도 점프",
    "TripB07": "SoC 빈칸 많음·B03 복사 의심",
    "TripB34": "SoC 빈칸 많음",
}


def heater_on(can):
    on = can > 0
    g = (on != on.shift()).cumsum()
    size = on.groupby(g).transform("size")
    return on & (size >= HEATER_MIN_S * 10)


def shade(ax, x, mask):
    g = (mask != mask.shift()).cumsum()
    for _, idx in mask[mask].groupby(g[mask]).groups.items():
        ax.axvspan(x[idx[0]], x[idx[-1]], color=ORANGE, alpha=0.15, lw=0)


paths = sorted(TRIPS.glob("Trip*_clean.csv"))
for p in paths:
    d = pd.read_csv(p, encoding="utf-8-sig")
    t = d["Trip"].iloc[0]
    x = d["Time [s]"] / 60
    panels = [
        ("속도 [km/h]", [("Velocity [km/h]", BLUE)]),
        ("전류 [A]", [("Battery Current [A]", BLUE)]),
        ("SoC [%]", [("SoC [%]", BLUE)]),
        ("공조 전력 [kW]", [("Heating Power CAN [kW]", ORANGE), ("AirCon Power [kW]", BLUE)]),
        ("배터리 온도 [°C]", [("Battery Temperature [°C]", BLUE)]),
    ]
    fig, axes = plt.subplots(len(panels), 1, figsize=(10, 9), sharex=True)
    for ax, (label, series) in zip(axes, panels):
        for col, color in series:
            if col in d:
                ax.plot(x, d[col], color=color, lw=1, label=col.split(" [")[0])
        ax.set_ylabel(label)
        ax.grid(alpha=0.3)
    hp = axes[3]
    if "Heating Power CAN [kW]" in d:
        shade(hp, x, heater_on(d["Heating Power CAN [kW]"]))
        hp.plot([], [], color=ORANGE, alpha=0.3, lw=8, label=f"히터 사용 (CAN>0, {HEATER_MIN_S}초 이상)")
    hp.legend(loc="upper right", fontsize=8, frameon=False)
    axes[-1].set_xlabel("시간 [분]")
    title = f"{t}  (외기온 평균 {d['Ambient Temperature [°C]'].mean():.1f}°C, 거리 {(d['Velocity [km/h]'] / 36000).sum():.1f} km)"
    if t in NOTES:
        title += f"\n※ {NOTES[t]}"
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(FIG / f"timeseries_{t}.png", dpi=110)
    plt.close(fig)
print(f"saved {len(paths)} figures to {FIG}")
