"""
Safe Route Victoria - Subtask A
Flask web application (connected to the provided Road_Accidents database).

Pages:
  Level 1  /              Landing page - 4 facts from the single Accident table
  Level 2  /crash-trends  Summary of accidents by environmental condition
  Level 3  /high-risk     Discover NEW facts: above-average condition combinations
           /data-sources  Data provenance / transparency page
"""

import os
import sqlite3
from flask import Flask, render_template, request

app = Flask(__name__)
DB_PATH = os.path.join(os.path.dirname(__file__), "Road_Accidents.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------
# LEVEL 1 : Landing Page - 4 facts from a SINGLE table (Accident)
# ---------------------------------------------------------------------
@app.route("/")
def landing():
    db = get_db()
    total_crashes = db.execute("SELECT COUNT(*) AS n FROM Accident").fetchone()["n"]
    dark_crashes = db.execute(
        "SELECT COUNT(*) AS n FROM Accident WHERE LIGHT_CONDITION IN (3,4,5,6)").fetchone()["n"]
    fatal_serious = db.execute(
        "SELECT COUNT(*) AS n FROM Accident "
        "WHERE NO_PERSONS_KILLED > 0 OR NO_PERSONS_INJ_SERIOUS > 0").fetchone()["n"]
    people_involved = db.execute(
        "SELECT COALESCE(SUM(NO_PERSONS),0) AS n FROM Accident").fetchone()["n"]
    db.close()
    facts = [
        {"label": "Total road crashes recorded",         "value": f"{total_crashes:,}"},
        {"label": "Crashes that happened in the dark",   "value": f"{dark_crashes:,}"},
        {"label": "Fatal or serious-injury crashes",     "value": f"{fatal_serious:,}"},
        {"label": "People involved in recorded crashes", "value": f"{people_involved:,}"},
    ]
    return render_template("landing.html", facts=facts)


# ---------------------------------------------------------------------
# LEVEL 2 : Crash Trends - JOIN + aggregate + filter + sort
# Improvements: summary cards, chart explanation, better empty state.
# ---------------------------------------------------------------------
@app.route("/crash-trends")
def crash_trends():
    db = get_db()

    years = [r["y"] for r in db.execute(
        "SELECT DISTINCT substr(ACCIDENT_DATE,-4) AS y FROM Accident ORDER BY y")]
    weathers = [r["ATMOSPH_COND_DESC"] for r in db.execute(
        "SELECT ATMOSPH_COND_DESC FROM Amospheric_Cond WHERE ATMOSPH_COND<>9 ORDER BY ATMOSPH_COND_DESC")]
    lights = [r["COND_NAME"] for r in db.execute(
        "SELECT COND_NAME FROM Light_Condition WHERE COND_ID<>9 ORDER BY COND_NAME")]
    surfaces = [r["SURFACE_COND_DESC"] for r in db.execute(
        "SELECT SURFACE_COND_DESC FROM Road_Surface_Cond WHERE SURFACE_COND<>9 ORDER BY SURFACE_COND_DESC")]

    f_year    = request.args.get("year")    or None
    f_weather = request.args.get("weather") or None
    f_light   = request.args.get("light")   or None
    f_surface = request.args.get("surface") or None

    sql = """
        SELECT  w.ATMOSPH_COND_DESC  AS weather,
                l.COND_NAME          AS light,
                s.SURFACE_COND_DESC  AS surface,
                COUNT(DISTINCT a.ACCIDENT_NO) AS num_accidents
        FROM        Accident             a
        JOIN        Atmospheric_Cond_Seq acs ON acs.ACCIDENT_NO = a.ACCIDENT_NO
        JOIN        Surface_Cond_Seq     scs ON scs.ACCIDENT_NO = a.ACCIDENT_NO
        JOIN        Amospheric_Cond      w   ON w.ATMOSPH_COND   = acs.ATMOSPH_COND
        JOIN        Light_Condition      l   ON l.COND_ID        = a.LIGHT_CONDITION
        JOIN        Road_Surface_Cond    s   ON s.SURFACE_COND   = scs.SURFACE_COND
        WHERE       a.LIGHT_CONDITION <> 9 AND acs.ATMOSPH_COND <> 9 AND scs.SURFACE_COND <> 9
    """
    params = []
    if f_year:    sql += " AND substr(a.ACCIDENT_DATE,-4) = ?"; params.append(f_year)
    if f_weather: sql += " AND w.ATMOSPH_COND_DESC = ?";        params.append(f_weather)
    if f_light:   sql += " AND l.COND_NAME = ?";                params.append(f_light)
    if f_surface: sql += " AND s.SURFACE_COND_DESC = ?";        params.append(f_surface)
    sql += " GROUP BY weather, light, surface ORDER BY num_accidents DESC"

    all_rows = db.execute(sql, params).fetchall()
    db.close()

    # Improvement 5: summary statistics
    stats = None
    if all_rows:
        top = all_rows[0]
        stats = {
            "num_combinations": len(all_rows),
            "top_combo": f"{top['weather']} + {top['light']} + {top['surface']}",
            "top_count": f"{top['num_accidents']:,}",
        }

    selected = {"year": f_year, "weather": f_weather,
                "light": f_light, "surface": f_surface}
    return render_template(
        "crash_trends.html",
        rows=all_rows[:25], chart_rows=all_rows[:10], stats=stats,
        years=years, weathers=weathers, lights=lights, surfaces=surfaces,
        selected=selected,
    )


# ---------------------------------------------------------------------
# LEVEL 3 : High-Risk Conditions - query-as-input (above average)
# Improvements: summary cards, Key Insight card, chart explanation.
# ---------------------------------------------------------------------
@app.route("/high-risk")
def high_risk():
    db = get_db()
    years = [r["y"] for r in db.execute(
        "SELECT DISTINCT substr(ACCIDENT_DATE,-4) AS y FROM Accident ORDER BY y")]
    f_year = request.args.get("year") or None

    year_filter, params = "", []
    if f_year:
        year_filter = "AND substr(a.ACCIDENT_DATE,-4) = ?"
        params = [f_year]

    sql = f"""
        WITH combo AS (
            SELECT  w.ATMOSPH_COND_DESC  AS weather,
                    l.COND_NAME          AS light,
                    s.SURFACE_COND_DESC  AS surface,
                    COUNT(DISTINCT a.ACCIDENT_NO) AS num_accidents
            FROM        Accident             a
            JOIN        Atmospheric_Cond_Seq acs ON acs.ACCIDENT_NO = a.ACCIDENT_NO
            JOIN        Surface_Cond_Seq     scs ON scs.ACCIDENT_NO = a.ACCIDENT_NO
            JOIN        Amospheric_Cond      w   ON w.ATMOSPH_COND   = acs.ATMOSPH_COND
            JOIN        Light_Condition      l   ON l.COND_ID        = a.LIGHT_CONDITION
            JOIN        Road_Surface_Cond    s   ON s.SURFACE_COND   = scs.SURFACE_COND
            WHERE       a.LIGHT_CONDITION <> 9 AND acs.ATMOSPH_COND <> 9 AND scs.SURFACE_COND <> 9
              {year_filter}
            GROUP BY    weather, light, surface
        ),
        stats AS (SELECT AVG(num_accidents) AS avg_accidents FROM combo)
        SELECT  combo.weather, combo.light, combo.surface, combo.num_accidents,
                ROUND(stats.avg_accidents, 1) AS avg_accidents, 'High' AS risk_level
        FROM        combo, stats
        WHERE       combo.num_accidents > stats.avg_accidents
        ORDER BY    combo.num_accidents DESC
    """
    all_rows = db.execute(sql, params).fetchall()
    db.close()

    avg_val = all_rows[0]["avg_accidents"] if all_rows else 0
    insight = None
    if all_rows and avg_val:
        top = all_rows[0]
        insight = {
            "combo": f"{top['weather']} + {top['light']} + {top['surface']}",
            "count": f"{top['num_accidents']:,}",
            "multiple": round(top["num_accidents"] / avg_val, 1),
            "num_above": len(all_rows),
            "avg": avg_val,
        }

    return render_template(
        "high_risk.html",
        rows=all_rows[:15], chart_rows=all_rows[:10], insight=insight,
        years=years, selected_year=f_year, avg_val=avg_val,
    )


# ---------------------------------------------------------------------
# Improvement 8 : Data Sources / transparency page
# ---------------------------------------------------------------------
@app.route("/data-sources")
def data_sources():
    return render_template("data_sources.html")


if __name__ == "__main__":
    app.run(debug=True, port=5000)
