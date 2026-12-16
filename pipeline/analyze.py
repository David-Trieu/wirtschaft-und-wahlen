"""Analyse: Korrelationen, Zeitversatz, Marktlage und ein kleines Vorhersagemodell.
Schreibt alles, was das Dashboard braucht, nach docs/data.json."""
import json
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "dwh.duckdb"
OUT = ROOT / "docs" / "data.json"

PARTEIEN = ["CDU/CSU", "AfD", "SPD", "Grüne", "Linke", "BSW", "FDP", "Sonstige"]
MARKT_SCHWELLE = 2.0  # Monatsrendite des DAX in %, ab der ein Markt als steigend/fallend gilt

MONATS_SQL = """
WITH umfragen AS (
    SELECT date_trunc('month', u.datum) AS monat, p.kuerzel AS partei, avg(u.anteil) AS anteil
    FROM fact_umfrage u
    JOIN dim_partei p USING (partei_id)
    JOIN dim_parlament pa USING (parlament_id)
    WHERE pa.kuerzel = 'Bundestag'
    GROUP BY ALL
),
indizes AS (
    SELECT date_trunc('month', datum) AS monat, index_name, arg_max(schlusskurs, datum) AS kurs
    FROM fact_index GROUP BY ALL
),
konjunktur AS (
    SELECT datum AS monat, kennzahl, wert FROM fact_konjunktur
)
SELECT * FROM (PIVOT umfragen ON partei USING first(anteil))
LEFT JOIN (PIVOT indizes ON index_name USING first(kurs)) USING (monat)
LEFT JOIN (PIVOT konjunktur ON kennzahl USING first(wert)) USING (monat)
ORDER BY monat
"""


def corr(a: pd.Series, b: pd.Series) -> float | None:
    m = a.notna() & b.notna()
    if m.sum() < 12:
        return None
    return round(float(np.corrcoef(a[m], b[m])[0, 1]), 3)


def main() -> None:
    con = duckdb.connect(str(DB), read_only=True)
    df = con.execute(MONATS_SQL).df()
    con.close()
    df["monat"] = pd.to_datetime(df["monat"])
    df = df.set_index("monat")
    # nur abgeschlossene Monate, die schon Umfragewerte haben
    df = df[df.index < pd.Timestamp(date.today().replace(day=1))].dropna(subset=["CDU/CSU"])
    parteien = [p for p in PARTEIEN if p in df.columns]

    # Veränderungen von Monat zu Monat
    chg = pd.DataFrame(index=df.index)
    for p in parteien:
        chg[p] = df[p].diff()
    chg["DAX"] = df["DAX"].pct_change() * 100
    chg["MSCI World"] = df["MSCI World"].pct_change() * 100
    chg["arbeitslosenquote"] = df["arbeitslosenquote"].diff()
    chg["inflation"] = df["inflation"].diff()
    faktoren = ["DAX", "MSCI World", "arbeitslosenquote", "inflation"]

    # 1) Korrelation der Niveaus (wie in der Power-BI-Arbeit) und der Veränderungen
    korrelation = {
        "niveau": {p: {f: corr(df[p], df[f]) for f in faktoren} for p in parteien},
        "veraenderung": {p: {f: corr(chg[p], chg[f]) for f in faktoren} for p in parteien},
    }

    # 2) Zeitversatz: wirkt eine Veränderung heute auf die Umfragen in 0..6 Monaten?
    zeitversatz = {p: {f: [corr(chg[p].shift(-lag), chg[f]) for lag in range(7)] for f in faktoren}
                   for p in parteien}

    # 3) Marktlage: durchschnittliche Veränderung je Partei in steigenden/stabilen/fallenden DAX-Monaten
    lage = np.where(chg["DAX"] > MARKT_SCHWELLE, "Steigender Markt",
                    np.where(chg["DAX"] < -MARKT_SCHWELLE, "Fallender Markt", "Stabiler Markt"))
    lage = pd.Series(lage, index=chg.index)[chg["DAX"].notna()]
    marktlage = {
        "anzahl_monate": lage.value_counts().to_dict(),
        "werte": {l: {p: round(float(chg.loc[lage[lage == l].index, p].mean()), 2)
                      for p in parteien if chg.loc[lage[lage == l].index, p].notna().sum() >= 3}
                  for l in ["Steigender Markt", "Stabiler Markt", "Fallender Markt"]},
    }

    # 4) Je Jahr: welche Partei hängt am stärksten (positiv) mit dem DAX zusammen?
    jahre = {}
    for jahr, g in df.groupby(df.index.year):
        werte = {p: corr(g[p], g["DAX"]) if g[p].notna().sum() >= 6 else None for p in parteien}
        werte = {p: v for p, v in werte.items() if v is not None}
        if len(g) >= 6 and werte:
            top = max(werte, key=werte.get)
            jahre[int(jahr)] = {"partei": top, "korrelation": werte[top]}

    # 5) Vorhersagemodell: Veränderung im nächsten Monat aus Wirtschaftsdaten + letzter Veränderung
    modell = {}
    for p in parteien:
        X = pd.concat([chg[faktoren], chg[p].rename("vormonat")], axis=1)
        y = chg[p].shift(-1)
        m = X.notna().all(axis=1) & y.notna()
        X, y = X[m].to_numpy(), y[m].to_numpy()
        if len(y) < 36:
            continue
        fehler_modell, fehler_naiv = [], []
        for train, test in TimeSeriesSplit(n_splits=5).split(X):
            reg = make_pipeline(StandardScaler(), Ridge(alpha=10.0)).fit(X[train], y[train])
            fehler_modell.extend(np.abs(reg.predict(X[test]) - y[test]))
            fehler_naiv.extend(np.abs(y[test]))  # Naive Annahme: keine Veränderung
        reg = make_pipeline(StandardScaler(), Ridge(alpha=10.0)).fit(X, y)
        letzte = pd.concat([chg[faktoren], chg[p].rename("vormonat")], axis=1).dropna().iloc[[-1]]
        mae_m, mae_n = float(np.mean(fehler_modell)), float(np.mean(fehler_naiv))
        modell[p] = {
            "mae_modell": round(mae_m, 3),
            "mae_naiv": round(mae_n, 3),
            "verbesserung_prozent": round((1 - mae_m / mae_n) * 100, 1),
            "prognose_naechster_monat": round(float(reg.predict(letzte.to_numpy())[0]), 2),
            "aktuell": round(float(df[p].dropna().iloc[-1]), 1),
            "gewichte": dict(zip(faktoren + ["vormonat"],
                                 [round(float(w), 3) for w in reg[-1].coef_])),
        }

    def liste(s: pd.Series):
        return [None if pd.isna(v) else round(float(v), 2) for v in s]

    out = {
        "stand": date.today().isoformat(),
        "zeitraum": [df.index.min().strftime("%Y-%m"), df.index.max().strftime("%Y-%m")],
        "anzahl_umfragen": int(duckdb.connect(str(DB), read_only=True).execute(
            "SELECT count(DISTINCT umfrage_id) FROM fact_umfrage JOIN dim_parlament USING (parlament_id) "
            "WHERE kuerzel = 'Bundestag'").fetchone()[0]),
        "parteien": parteien,
        "faktoren": faktoren,
        "monate": [m.strftime("%Y-%m") for m in df.index],
        "reihen": {c: liste(df[c]) for c in parteien + faktoren},
        "korrelation": korrelation,
        "zeitversatz": zeitversatz,
        "marktlage": marktlage,
        "jahre": jahre,
        "modell": modell,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{OUT.name}: {len(df)} Monate, {out['zeitraum']}")
    for p, v in modell.items():
        print(f"  {p:9s} Modell-MAE {v['mae_modell']:.2f} vs. naiv {v['mae_naiv']:.2f} "
              f"({v['verbesserung_prozent']:+.1f} %)")


if __name__ == "__main__":
    main()
