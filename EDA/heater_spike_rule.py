# 난방 전력(Heating Power CAN) 튀는 값 정리 규칙
#   가. 꺼져 있다가 잠깐 켜짐: 앞뒤가 0인 켜짐 구간(>0)이 10초 미만이고 최댓값 4.9 kW 초과 → 그 구간을 0으로
#   나. 약하게 틀던 중 갑자기 튐: 4.9 kW 초과 구간이 10초 미만이고, 직전·직후 값이 모두 2.5 kW 미만 → 튀기 직전 값으로
#   (가 → 나 순서로 적용, 0.1초 간격이므로 10초 = 100행. 트립 처음·끝에 걸친 구간은 앞이나 뒤 값이 없어 바꾸지 않음)
#   적용 후 HVAC Power [kW] = Heating Power CAN + AirCon Power 다시 계산
import sys
from pathlib import Path
import numpy as np
import pandas as pd

CAN, AC, HVAC = "Heating Power CAN [kW]", "AirCon Power [kW]", "HVAC Power [kW]"
HIGH, LOW, MAX_ROWS = 4.9, 2.5, 100


def runs(mask):
    """True가 이어진 구간의 (시작, 끝+1) 목록"""
    m = np.r_[False, mask, False].astype(int)
    d = np.diff(m)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def apply_rules(v):
    v = v.copy()
    n = len(v)
    log = []
    for s, e in runs(v > 0):                                   # 가
        if s == 0 or e == n:
            continue
        if e - s < MAX_ROWS and v[s:e].max() > HIGH:
            log.append(("가", s, e, v[s:e].max(), 0.0))
            v[s:e] = 0.0
    for s, e in runs(v > HIGH):                                # 나
        if s == 0 or e == n:
            continue
        if e - s < MAX_ROWS and v[s - 1] < LOW and v[e] < LOW:
            log.append(("나", s, e, v[s:e].max(), v[s - 1]))
            v[s:e] = v[s - 1]
    return v, log


if __name__ == "__main__":
    trip_dir = Path(sys.argv[1])
    rows = []
    for f in sorted(trip_dir.glob("Trip*_clean.csv")):
        df = pd.read_csv(f, encoding="utf-8-sig")
        new, log = apply_rules(df[CAN].to_numpy(dtype=float))
        if not log:
            continue
        t = df["Time [s]"].to_numpy()
        for rule, s, e, peak, fill in log:
            rows.append([df["Trip"].iloc[0], rule, t[s], t[e - 1], e - s, round(peak, 3), round(fill, 3)])
        df[CAN] = new
        df[HVAC] = df[CAN] + df[AC]
        df.to_csv(f, index=False, encoding="utf-8-sig")
    out = pd.DataFrame(rows, columns=["Trip", "규칙", "시작 [s]", "끝 [s]", "바꾼 행 수", "원래 최댓값 [kW]", "바꾼 값 [kW]"])
    out.to_csv(sys.argv[2], index=False, encoding="utf-8-sig")
    print(out.groupby("규칙").agg(구간=("Trip", "size"), 행=("바꾼 행 수", "sum"), 트립=("Trip", "nunique")))
