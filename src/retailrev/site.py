"""Build the interactive case study: one self-contained HTML page, generated from outputs/*.csv.

python -m retailrev.site     # -> site/index.html (open it in any browser; no server needed)
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from retailrev.paths import OUTPUTS, ROOT

OUT = ROOT / "site" / "index.html"
DAILY_ROWS = 59_181_090  # rows in stg_sales_daily: one per product, store and day (data quality checks)
TEMPLATE = Path(__file__).with_name("site_template.html")
PARTS = {
    "volume_effect": "Existing products: volume",
    "mix_effect": "Existing products: mix",
    "price_effect": "Existing products: price",
    "launch_annualization_effect": "Last year’s launches, full year",
    "new_listings_effect": "New listings",
    "lost_listings_effect": "Lost listings",
}


def page_data() -> dict:
    comp = pd.read_csv(OUTPUTS / "comp_sales.csv")
    br = pd.read_csv(OUTPUTS / "revenue_bridge.csv")
    seg = pd.read_csv(OUTPUTS / "segment_profile.csv")
    el = pd.read_csv(OUTPUTS / "price_elasticity.csv")
    ann = pd.read_csv(OUTPUTS / "annual_revenue.csv").set_index("fiscal_year").revenue_52wk
    seg["stockout_share"] = seg.stockout_lost / seg.stockout_lost.sum()
    hh = br[(br.fiscal_year == 2016) & (br.level == "Category") & (br.segment == "HOUSEHOLD")].iloc[0]
    main = el[(el.spec == "Poisson, all item-stores") & el.dept_id.str.startswith("HOUSEHOLD")]
    total = br[br.level == "Total"].sort_values("fiscal_year")
    return {
        "growth": comp.rename(columns={"total_growth_52wk": "total", "comp_growth": "comp"})[
            ["fiscal_year", "total", "comp"]
        ].to_dict("records"),
        "bridge": [
            {
                "year": int(b.fiscal_year),
                "prior": float(b.revenue_prior),
                "current": float(b.revenue_current),
                "parts": [{"name": n, "v": float(b[c])} for c, n in PARTS.items()],
            }
            for _, b in total.iterrows()
        ],
        "segments": seg.assign(playbook=seg.playbook.str.replace("'", "\u2019"))[
            ["segment", "product_share", "revenue_share", "stockout_share", "playbook"]
        ].to_dict("records"),
        "alert": pd.read_csv(OUTPUTS / "alert_validation.csv").round(4).to_dict("records"),
        "matched": pd.read_csv(OUTPUTS / "alert_validation_matched.csv").round(4).to_dict("records"),
        "household": float(hh.revenue_current),
        "elasticity": round(float(main.elasticity.mean()), 2),
        "growth_total": float(ann[2016] / ann[2012] - 1),
        "worst_comp": float(comp.comp_growth.min()),
        "why": pd.read_csv(OUTPUTS / "availability_decomposition.csv")
        .query("level == 'Total'")[["fiscal_year", "availability_pts", "rate_of_sale_pts", "comp_growth"]]
        .to_dict("records"),
        "snap": pd.read_csv(OUTPUTS / "snap_lift.csv")
        .query("state_id != 'ALL'")[["cat_id", "state_id", "snap_lift"]]
        .to_dict("records"),
        "outlook": pd.read_csv(OUTPUTS / "outlook_fy2017.csv")[
            ["method", "selected", "fy2017_forecast", "range_low", "range_high", "growth_vs_fy2016", "mean_abs_full_year_error"]
        ].to_dict("records"),
        "scale": scale(),
        "snap_products": float(seg.set_index("segment").loc["SNAP-driven staples", "product_share"]),
        "snap_losses": float(seg.set_index("segment").loc["SNAP-driven staples", "stockout_share"]),
    }


def scale() -> dict:
    """The size of the work behind the page, counted from the repo rather than typed in."""
    tests = sum(f.read_text().count("\ndef test_") for f in (ROOT / "tests").glob("test_*.py"))
    tabs = len([f for f in (ROOT / "dashboard").glob("*.py") if f.stem not in ("__init__", "common")])
    dbt_checks = int(re.search(r"(\d+) dbt data checks", (ROOT / "README.md").read_text()).group(1))
    return {"rows": DAILY_ROWS, "tests": tests, "tabs": tabs, "dbt_checks": dbt_checks}


def fixed_note() -> str:
    """Why the fixed-day rule looks weak at matched volume: it has to wait this long to stay that quiet."""
    a = pd.read_csv(OUTPUTS / "alert_validation.csv")
    f = a[(a.gap_days == 7) & (a.rule == "Fixed days")].sort_values("volume")
    vol = float(pd.read_csv(OUTPUTS / "alert_validation_matched.csv").volume.iloc[0])
    days = float(np.interp(np.log(vol), np.log(f.volume), f.setting))
    five = float(f.set_index("setting").loc[5, "volume"])
    return (
        f"At the same volume a fixed rule must wait about {days:.0f} days, which is why it catches so little; "
        f"a 5-day rule catches every 7-day gap, but at about {five:.0f} alerts a day."
    )


def build() -> None:
    d = page_data()
    html = TEMPLATE.read_text(encoding="utf-8")
    why14 = next(w for w in d["why"] if w["fiscal_year"] == 2014)
    food = [x["snap_lift"] for x in d["snap"] if x["cat_id"] == "FOODS"]
    chosen = next(o for o in d["outlook"] if o["selected"])
    naive = next(o for o in d["outlook"] if o["method"] == "Chain run-rate")
    money = lambda v: f"${v / 1e6:.1f}M"  # noqa: E731
    html = (
        html.replace("__GROWTH__", f"{d['growth_total']:.0%}")
        .replace("__ELASTTXT__", f"{d['elasticity']:.2f}".replace("-", "\u2212"))
        .replace("__ELAST__", f"{d['elasticity']:.2f}")
        .replace("__WORST__", f"{d['worst_comp']:.1%}".replace("-", "\u2212"))
        .replace("__SNAPP__", f"{d['snap_products']:.0%}")
        .replace("__SNAPL__", f"{d['snap_losses']:.0%}")
        .replace("__FIXEDNOTE__", fixed_note())
        .replace("__ROWS__", f"{d['scale']['rows'] / 1e6:.0f}M")
        .replace("__TESTS__", str(d["scale"]["tests"]))
        .replace("__DBT__", str(d["scale"]["dbt_checks"]))
        .replace("__TABS__", str(d["scale"]["tabs"]))
        .replace("__AVAILPTS__", f"{-why14['availability_pts'] * 100:.1f}")
        .replace("__RATEPTS__", f"{-why14['rate_of_sale_pts'] * 100:.1f}")
        .replace("__COMPPTS__", f"{-why14['comp_growth'] * 100:.1f}")
        .replace("__SNAPLO__", f"{min(food):.0%}")
        .replace("__SNAPHI__", f"{max(food):.0%}")
        .replace("__FCAST__", money(chosen["fy2017_forecast"]))
        .replace("__FLO__", money(chosen["range_low"]))
        .replace("__FHI__", money(chosen["range_high"]))
        .replace("__FERR__", f"{chosen['mean_abs_full_year_error']:.1%}")
        .replace("__NAIVE__", money(naive["fy2017_forecast"]))
    )
    html = html.replace("__DATA__", json.dumps(d).replace("</", "<\\/"))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"  wrote site/index.html ({len(html) / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
