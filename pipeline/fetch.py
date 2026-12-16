"""Extract: lädt die Rohdaten aus offenen Quellen nach data/raw/."""
import json
from pathlib import Path

import requests

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
UA = {"User-Agent": "Mozilla/5.0 (wirtschaft-und-wahlen data pipeline)"}

# Yahoo-Finance-Symbole der beiden Indizes
INDICES = {"DAX": "^GDAXI", "MSCI World": "^990100-USD-STRD"}

# Eurostat-Reihen für Deutschland (monatlich)
EUROSTAT = {
    "arbeitslosenquote": "une_rt_m?geo=DE&s_adj=SA&age=TOTAL&sex=T&unit=PC_ACT",
    "inflation": "prc_hicp_manr?geo=DE&coicop=CP00&unit=RCH_A",
}
EUROSTAT_BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"


def get(url: str) -> dict:
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    return r.json()


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)

    print("Umfragen von dawum.de ...")
    (RAW / "dawum.json").write_text(json.dumps(get("https://api.dawum.de/"), ensure_ascii=False))

    for name, symbol in INDICES.items():
        print(f"{name} von Yahoo Finance ...")
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(symbol)}"
               "?period1=1388534400&period2=9999999999&interval=1d")
        res = get(url)["chart"]["result"][0]
        rows = [{"ts": t, "close": c} for t, c in
                zip(res["timestamp"], res["indicators"]["quote"][0]["close"]) if c is not None]
        (RAW / f"index_{name.replace(' ', '_').lower()}.json").write_text(json.dumps(rows))

    for name, query in EUROSTAT.items():
        print(f"{name} von Eurostat ...")
        d = get(EUROSTAT_BASE + query + "&sinceTimePeriod=2014-01")
        times = d["dimension"]["time"]["category"]["index"]  # {"2014-01": 0, ...}
        rows = [{"monat": m, "wert": d["value"][str(i)]} for m, i in times.items() if str(i) in d["value"]]
        (RAW / f"eurostat_{name}.json").write_text(json.dumps(rows))

    print("Fertig.")


if __name__ == "__main__":
    main()
