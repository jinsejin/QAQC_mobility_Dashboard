# 초 단위 주행 기록(preprocessed/trips)에서 트립별 추가 지표를 한 번 계산해 extra/트립_초단위지표.csv로 저장
# (배포 앱은 원본 기록 없이 이 작은 표만 읽음). 실행: .venv\Scripts\python.exe dashboard_final\tools\make_extra.py
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "preprocessed" / "trips"
OUT = Path(__file__).resolve().parents[1] / "extra" / "트립_초단위지표.csv"
ERR = {"TripA03", "TripA05", "TripA06", "TripA13"}   # 히터 값 오류 트립: 냉난방 값은 비움
rows = []
for f in sorted(SRC.glob("Trip*_clean.csv")):
    d = pd.read_csv(f, encoding="utf-8-sig")
    trip = f.stem.replace("_clean", "").replace("A30_31", "A30+31")
    dt = d["Time [s]"].diff().median()
    v = d["Velocity [km/h]"]
    p_kw = -(d["Battery Voltage [V]"] * d["Battery Current [A]"]) / 1000      # 방전 = +
    hv = d["HVAC Power [kW]"]; ht = d["Heating Power CAN [kW]"]
    stop = v < 1
    e_all = p_kw.clip(lower=None).sum() * dt / 3600
    e_stop = p_kw[stop].sum() * dt / 3600
    h_stop = hv[stop].sum() * dt / 3600
    rows.append({"트립": trip, "계절": "여름" if trip[4] == "A" else "겨울",
                 "운행 시간(분)": len(d) * dt / 60, "정차 시간 비중(%)": stop.mean() * 100,
                 "90 km/h 초과 비중(%)": v[v > 90].sum() / v.sum() * 100 if v.sum() > 0 else 0,   # 이동 거리 기준
                 "정차 중 에너지 비중(%)": e_stop / e_all * 100 if e_all > 0 else np.nan,
                 "정차 중 냉난방 비중(%)": (h_stop / e_stop * 100 if e_stop > 0 else np.nan) if trip not in ERR else np.nan,
                 "정차 중 평균 전력(kW)": p_kw[stop].mean() if stop.any() else np.nan,
                 "정차 중 히터 전력(kW)": ht[stop].mean() if (stop.any() and trip not in ERR) else np.nan,
                 "정차 에너지(Wh)": e_stop * 1000, "전체 에너지(Wh)": e_all * 1000, "정차 냉난방(Wh)": h_stop * 1000 if trip not in ERR else np.nan,
                 "정차 시간(초)": stop.sum() * dt, "정차 히터(Wh)": ht[stop].sum() * dt / 3.6 if trip not in ERR else np.nan})
pd.DataFrame(rows).round(3).to_csv(OUT, index=False, encoding="utf-8-sig")
print(OUT, len(rows))
