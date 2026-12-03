# Tableau Public quickstart: a one-page dashboard in about an hour

A one-page version of the story for Tableau Public, built from four small files in `outputs/tableau/public/`. Each file is shaped so every sheet is drag-and-drop: no joins, blends or table calculations. For the full two-page build, see the [full Tableau guide](tableau_build_guide.md).

Regenerate the files any time with `python -m retailrev.tableau --public` (it reads only `outputs/*.csv`).

**Live version:** [Walmart Revenue Performance Review on Tableau Public](https://public.tableau.com/app/profile/maxwell.liston/viz/WalmartRevenuePerformanceReview/Dashboard).

**Shortcut:** the finished dashboard is already built as [`outputs/tableau/walmart_revenue_review.twbx`](../outputs/tableau/walmart_revenue_review.twbx). It packages its own data as Tableau extracts, so it opens in Tableau Public with no setup: open it, check it, then **File → Save to Tableau Public As…** (step 6). Rebuild it after the files change with `python -m retailrev.tableau_workbook`, which needs Tableau's Hyper API (`pip install tableauhyperapi`). The steps below build the same page by hand.

| File | One row per | Feeds |
|---|---|---|
| `kpis.csv` | headline number (5) | KPI tiles |
| `growth.csv` | fiscal year × measure | Total vs comparable growth |
| `segments.csv` | segment × measure | Segments: products vs revenue vs stock-outs |
| `outlook.csv` | fiscal week × series | FY2017 outlook line |

## 0. Setup (5 min)
1. Install **Tableau Public Desktop** (free, Mac and Windows) from public.tableau.com, then sign in with a free Tableau Public account.
2. **Connect → Text file →** `outputs/tableau/public/kpis.csv`.
3. **Data → New Data Source** for each of the other three files. Keep them separate. Don't join them.
4. In `growth`, `outlook` and `segments`, right-click `fiscal_year`, `fiscal_week` and `segment_order` → **Convert to Dimension**, then **Convert to Discrete**.

## 1. Sheet "KPIs" (10 min) · `kpis`
1. Drag `kpi` to **Columns**, then sort it by `order` (right-click `kpi` → *Sort* → *Field* → `order`, Minimum, Ascending).
2. Drag `display` to **Text** on the Marks card, then `note` to **Text** as well.
3. Drag `kpi` to **Text** too. Click **Text** and lay out the label as three lines: `<kpi>` (size 9, `#4a4f66`), `<display>` (size 22, bold, `#931a26`) and `<note>` (size 9, `#4a4f66`).
4. Right-click the column header → uncheck *Show Header*, since the label now carries the name.

## 2. Sheet "Growth" (10 min) · `growth`
1. `fiscal_year` to **Columns**, then `measure` to **Columns** to the right of it, so the bars sit side by side.
2. `growth` to **Rows**. Right-click the axis → *Format* → *Numbers* → *Percentage*, 0 decimals.
3. `color_key` to **Color**, then *Edit Colors*: **Total** `#2f3e6e` (navy), **Comp up** `#1d6b74` (teal), **Comp down** `#931a26` (crimson).
4. `label` to **Label**.
5. Use the title as the legend: *"Revenue grew every year; the same products sold less for three"*, with a second line saying which bar is which (comparable sales in red or teal, total growth in navy).

## 3. Sheet "Segments" (10 min) · `segments`
1. `segment_order` then `segment` to **Rows**. Right-click `segment_order` → uncheck *Show Header*.
2. `measure` to **Rows** after `segment`, so each segment gets three bars, and `measure` to **Color** as well.
3. `share` to **Columns**. Format the axis as a percentage, 0 decimals.
4. Colors: **Share of products** `#2f3e6e`, **Share of revenue** `#1d6b74`, **Share of stock-out losses** `#931a26`.
5. `playbook` to **Tooltip**.
6. Title: *"SNAP-driven staples: 14% of products, 41% of stock-out losses"*.

## 4. Sheet "Outlook" (10 min) · `outlook`
1. `fiscal_week` to **Columns** (keep it discrete or make it continuous), `revenue` to **Rows**.
2. `series` to **Color**: **FY2016 actual** `#2f3e6e`, **FY2017 actual** `#1d6b74`, **FY2017 forecast** `#8fc1c6`.
3. The lighter teal makes the forecast read as a projection.
4. Format the axis as currency (`$`, 0 decimals, display units: thousands).
5. Title: *"FY2017 is tracking to $48.7M (+13.8%)"*.

## 5. Dashboard (10 min)
**Size:** Fixed, 1200 × 820. Background `#fbf3e4`.

```
┌──────────────────────────────────────────────────────────────┐
│ Walmart Revenue Performance Review                            │
│ Revenue grew 65%, but the same products sold less for 3 years │
├──────────────────────────────────────────────────────────────┤
│ KPIs (5 tiles)                                                │
├──────────────────────────────┬───────────────────────────────┤
│ Growth                       │ Segments                      │
├──────────────────────────────┴───────────────────────────────┤
│ Outlook                                                       │
├──────────────────────────────────────────────────────────────┤
│ Source: M5 competition data · code: github.com/MaxListon/...  │
└──────────────────────────────────────────────────────────────┘
```

1. Drag in a **Text** object for the title and subtitle, then the four sheets in the layout above.
2. Turn off the legends that the titles already explain. Keep the Segments legend.
3. Add a **Text** footer with the data source and the GitHub link.

## 6. Publish (5 min)
1. **File → Save to Tableau Public As…** → title it **Walmart Revenue Performance Review**.
2. On the published page, edit the description: one line on the finding, plus the GitHub link.
3. Copy the URL and add it to the README's link row (next to the dashboard link) and to your resume.

## Check before publishing
- The KPI tiles read **$42.8M · +5.6% · 43% · $0.79M · $48.7M**: the same numbers as the executive summary.
- No chart uses two y-axes.
- Colors match the case-study page: crimson for declines and losses, teal for gains, navy for totals.
