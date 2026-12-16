"""Transform + Load: baut aus den Rohdaten ein Sternschema in DuckDB (data/dwh.duckdb)."""
import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "dwh.duckdb"


def load_json(name: str):
    return json.loads((RAW / name).read_text())


def main() -> None:
    d = load_json("dawum.json")

    dim_partei = pd.DataFrame([{"partei_id": int(k), "kuerzel": v["Shortcut"], "name": v["Name"]}
                               for k, v in d["Parties"].items()])
    dim_parlament = pd.DataFrame([{"parlament_id": int(k), "name": v["Name"], "kuerzel": v["Shortcut"]}
                                  for k, v in d["Parliaments"].items()])
    dim_institut = pd.DataFrame([{"institut_id": int(k), "name": v["Name"]}
                                 for k, v in d["Institutes"].items()])

    fakten = []
    for sid, s in d["Surveys"].items():
        for pid, anteil in s["Results"].items():
            fakten.append({"umfrage_id": int(sid), "datum": s["Date"], "parlament_id": int(s["Parliament_ID"]),
                           "institut_id": int(s["Institute_ID"]), "befragte": int(s["Surveyed_Persons"] or 0),
                           "partei_id": int(pid), "anteil": float(anteil)})
    fact_umfrage = pd.DataFrame(fakten)
    fact_umfrage["datum"] = pd.to_datetime(fact_umfrage["datum"]).dt.date

    idx = []
    for name, f in [("DAX", "index_dax.json"), ("MSCI World", "index_msci_world.json")]:
        df = pd.DataFrame(load_json(f))
        df["datum"] = pd.to_datetime(df["ts"], unit="s").dt.date
        df["index_name"] = name
        idx.append(df[["datum", "index_name", "close"]].rename(columns={"close": "schlusskurs"}))
    fact_index = pd.concat(idx).drop_duplicates(["datum", "index_name"])

    konj = []
    for kennzahl in ["arbeitslosenquote", "inflation"]:
        df = pd.DataFrame(load_json(f"eurostat_{kennzahl}.json"))
        df["datum"] = pd.to_datetime(df["monat"] + "-01").dt.date
        df["kennzahl"] = kennzahl
        konj.append(df[["datum", "kennzahl", "wert"]])
    fact_konjunktur = pd.concat(konj)

    alle_daten = pd.concat([fact_umfrage["datum"], fact_index["datum"], fact_konjunktur["datum"]])
    tage = pd.date_range(alle_daten.min(), alle_daten.max(), freq="D")
    dim_datum = pd.DataFrame({"datum": tage.date, "jahr": tage.year, "quartal": tage.quarter,
                              "monat": tage.month, "wochentag": tage.dayofweek + 1})

    DB.unlink(missing_ok=True)
    con = duckdb.connect(str(DB))
    for name in ["dim_datum", "dim_partei", "dim_parlament", "dim_institut",
                 "fact_umfrage", "fact_index", "fact_konjunktur"]:
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM {name}")
        print(f"{name}: {con.execute(f'SELECT count(*) FROM {name}').fetchone()[0]} Zeilen")
    con.close()


if __name__ == "__main__":
    main()
