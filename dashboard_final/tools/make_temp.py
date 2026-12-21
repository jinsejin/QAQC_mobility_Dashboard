# 초 단위 주행 기록(preprocessed/trips)에서 1분 구간별 평균 온도(배터리·실내·외기)를 계산해 extra/트립_분단위온도.csv로 저장
# 구간번호 = floor(Time[s] / 60) + 1 (10_구간_예측이탈_SoC.csv의 구간번호와 같은 기준). 3페이지 '1분 단위 흐름'의 온도 그래프에 씀
# 실행: .venv\Scripts\python.exe dashboard_final\tools\make_temp.py
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "preprocessed" / "trips"
OUT = Path(__file__).resolve().parents[1] / "extra" / "트립_분단위온도.csv"
COLS = {"Battery Temperature [°C]": "배터리(°C)", "Cabin Temperature Sensor [°C]": "실내(°C)", "Ambient Temperature [°C]": "외기(°C)"}
out = []
for f in sorted(SRC.glob("Trip*_clean.csv")):
    d = pd.read_csv(f, encoding="utf-8-sig", usecols=["Time [s]"] + list(COLS))
    d["구간번호"] = (d["Time [s]"] // 60 + 1).astype(int)
    m = d.groupby("구간번호")[list(COLS)].mean().rename(columns=COLS).reset_index()
    m.insert(0, "트립", f.stem.replace("_clean", ""))
    out.append(m)
pd.concat(out).round(1).to_csv(OUT, index=False, encoding="utf-8-sig")
print(OUT, sum(len(x) for x in out))
