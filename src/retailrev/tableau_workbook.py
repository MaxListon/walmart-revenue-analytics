"""Write a one-page Tableau workbook (.twbx) from the four public extracts.

The workbook packages its own data (the CSVs plus a Tableau .hyper extract of
each), so it opens in Tableau Public or Tableau Desktop with no setup.  Building
it needs Tableau's Hyper API (pip install tableauhyperapi).  Regenerate the
extracts first if the outputs change:

    python -m retailrev.tableau --public
    python -m retailrev.tableau_workbook
"""

from __future__ import annotations

import tempfile
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd

from retailrev.paths import OUTPUTS

PUBLIC = OUTPUTS / "tableau" / "public"
WORKBOOK = OUTPUTS / "tableau" / "walmart_revenue_review.twbx"
TITLE = "Walmart Revenue Performance Review"
SUBTITLE = "Revenue grew 65% in four years, but the products already on the shelves sold less for three of them."
FOOTER = (
    "Data: M5 forecasting competition (Walmart), 10 stores, 3,049 products, Jan 2011 to May 2016. "
    "Fiscal years run February to January. Code and method: github.com/MaxListon/walmart-revenue-analytics"
)

# Same palette as the case-study page.
INK, INK2, PAPER, CARD, RULE = "#1d2340", "#4a4f66", "#fbf3e4", "#fffaf1", "#e3d6c1"
RED, TEAL, SLATE, LIGHT_TEAL = "#931a26", "#1d6b74", "#2f3e6e", "#8fc1c6"

# column -> (tableau datatype, role, type, caption, default number format)
SOURCES: dict[str, dict[str, tuple[str, str, str, str, str]]] = {
    "growth": {
        "fiscal_year": ("integer", "dimension", "ordinal", "Fiscal year", ""),
        "measure": ("string", "dimension", "nominal", "Measure", ""),
        "growth": ("real", "measure", "quantitative", "Growth vs prior year", "p0%"),
        "color_key": ("string", "dimension", "nominal", "Direction", ""),
        "label": ("string", "dimension", "nominal", "Label", ""),
    },
    "segments": {
        "segment_order": ("integer", "dimension", "ordinal", "Segment order", ""),
        "segment": ("string", "dimension", "nominal", "Segment", ""),
        "playbook": ("string", "dimension", "nominal", "Playbook", ""),
        "measure": ("string", "dimension", "nominal", "Measure", ""),
        "share": ("real", "measure", "quantitative", "Share", "p0%"),
    },
    "outlook": {
        "fiscal_year": ("integer", "dimension", "ordinal", "Fiscal year", ""),
        "fiscal_week": ("integer", "dimension", "quantitative", "Fiscal week", ""),
        "series": ("string", "dimension", "nominal", "Series", ""),
        "revenue": ("real", "measure", "quantitative", "Revenue", 'c"$"#,##0,K;("$"#,##0,K)'),
    },
}
PALETTES = {
    "growth": ("color_key", {"Total": SLATE, "Comp up": TEAL, "Comp down": RED}),
    "segments": ("measure", {"Share of products": SLATE, "Share of revenue": TEAL, "Share of stock-out losses": RED}),
    "outlook": ("series", {"FY2016 actual": SLATE, "FY2017 actual": TEAL, "FY2017 forecast": LIGHT_TEAL}),
}
# Short display names so the growth chart's bar labels sit flat under each year.
ALIASES = {("growth", "measure"): {"Comparable sales": "Comp", "Total growth": "Total"}}
REMOTE_TYPE = {"integer": 20, "real": 5, "string": 129}
EXTRACT_STAMP = "11/22/2026 10:40:00 PM"  # fixed so rebuilds are identical
DERIVATION_PREFIX = {"None": "none", "Sum": "sum", "Attribute": "attr"}


def _uid(key: str) -> str:
    """Stable simple-id so the file is identical on every build."""
    return "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"walmart-revenue-review/{key}")).upper() + "}"


def _ds(name: str) -> str:
    return f"federated.{name}"


def _local(src: str, col: str, derivation: str = "None") -> str:
    """Column-instance name inside one data source, e.g. [sum:growth:qk]."""
    typ = SOURCES[src][col][2]
    if derivation == "Attribute":
        typ = "nominal"
    suffix = {"nominal": "nk", "ordinal": "ok", "quantitative": "qk"}[typ]
    return f"[{DERIVATION_PREFIX[derivation]}:{col}:{suffix}]"


def _inst(src: str, col: str, derivation: str = "None") -> str:
    """Fully qualified column-instance reference, e.g. [federated.growth].[sum:growth:qk]."""
    return f"[{_ds(src)}].{_local(src, col, derivation)}"


def _column_decl(src: str, col: str) -> str:
    dt, role, typ, caption, fmt = SOURCES[src][col]
    fmt_attr = f" default-format='{escape(fmt, {chr(34): '&quot;'})}'" if fmt else ""
    head = f"<column caption='{caption}' datatype='{dt}'{fmt_attr} name='[{col}]' role='{role}' type='{typ}'"
    aliases = ALIASES.get((src, col))
    if not aliases:
        return head + " />"
    body = "".join(f"<alias key='&quot;{escape(k)}&quot;' value='{escape(v)}' />" for k, v in aliases.items())
    return f"{head}><aliases>{body}</aliases></column>"


def _palette(field: str, mapping: dict[str, str]) -> str:
    maps = "".join(f"<map to='{hex_}'><bucket>&quot;{escape(k)}&quot;</bucket></map>" for k, hex_ in mapping.items())
    return f"<encoding attr='color' field='{field}' type='palette'>{maps}</encoding>"


def datasource_xml(src: str) -> str:
    cols = SOURCES[src]
    rel_cols = "".join(f"<column datatype='{spec[0]}' name='{c}' ordinal='{i}' />" for i, (c, spec) in enumerate(cols.items()))

    def meta(parent: str) -> str:
        return "".join(
            f"<metadata-record class='column'><remote-name>{c}</remote-name>"
            f"<remote-type>{REMOTE_TYPE[spec[0]]}</remote-type><local-name>[{c}]</local-name>"
            f"<parent-name>[{parent}]</parent-name><remote-alias>{c}</remote-alias><ordinal>{i}</ordinal>"
            f"<local-type>{spec[0]}</local-type><aggregation>{'Sum' if spec[0] != 'string' else 'Count'}</aggregation>"
            f"<contains-null>true</contains-null></metadata-record>"
            for i, (c, spec) in enumerate(cols.items())
        )

    # The colored field is declared on the data source too; Tableau ignores a palette otherwise.
    field, mapping = PALETTES[src]
    decl = "".join(_column_decl(src, c) for c in cols) + (
        f"<column-instance column='[{field}]' derivation='None' name='{_local(src, field)}' pivot='key' type='nominal' />"
    )
    # Tableau Public only opens workbooks whose data sources are extracts, so each
    # source points at a packaged .hyper file as well as the CSV it was built from.
    extract = (
        "<extract count='-1' enabled='true' units='records'>"
        "<connection access_mode='readonly' authentication='auth-none' author-locale='en_US' class='hyper' "
        f"dbname='Data/Extracts/{src}.hyper' default-settings='hyper' schema='Extract' sslmode='' "
        f"tablename='Extract' update-time='{EXTRACT_STAMP}' username='tableau_internal_user'>"
        "<relation name='Extract' table='[Extract].[Extract]' type='table' />"
        f"<metadata-records>{meta('Extract')}</metadata-records></connection></extract>"
    )
    # Color assignments live on the data source, so every sheet using the field shares them.
    style = f"<style><style-rule element='mark'>{_palette(_local(src, field), mapping)}</style-rule></style>"
    return (
        f"<datasource caption='{src}' inline='true' name='{_ds(src)}' version='18.1'>"
        f"<connection class='federated'><named-connections>"
        f"<named-connection caption='{src}' name='textscan.{src}'>"
        f"<connection class='textscan' directory='Data/public' filename='{src}.csv' password='' server='' />"
        f"</named-connection></named-connections>"
        f"<relation connection='textscan.{src}' name='{src}.csv' table='[{src}#csv]' type='table'>"
        f"<columns character-set='UTF-8' header='yes' locale='en_US' separator=','>{rel_cols}</columns></relation>"
        f"<metadata-records>{meta(src + '.csv')}</metadata-records></connection>{decl}{extract}{style}</datasource>"
    )


def write_extracts(folder: Path) -> dict[str, Path]:
    """One .hyper extract per source (schema and table both named Extract, as Tableau writes them)."""
    from tableauhyperapi import (
        NULLABLE,
        Connection,
        CreateMode,
        HyperProcess,
        Inserter,
        SqlType,
        TableDefinition,
        TableName,
        Telemetry,
    )

    sql_type = {"integer": SqlType.big_int, "real": SqlType.double, "string": SqlType.text}
    paths: dict[str, Path] = {}
    params = {"log_dir": str(folder)}
    with HyperProcess(telemetry=Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters=params) as hyper:
        for src, cols in SOURCES.items():
            df = pd.read_csv(PUBLIC / f"{src}.csv")[list(cols)]
            table = TableDefinition(
                TableName("Extract", "Extract"),
                [TableDefinition.Column(c, sql_type[spec[0]](), NULLABLE) for c, spec in cols.items()],
            )
            rows = [
                [None if pd.isna(v) else (int(v) if cols[c][0] == "integer" else v) for c, v in zip(cols, rec)]
                for rec in df.itertuples(index=False)
            ]
            path = folder / f"{src}.hyper"
            with Connection(hyper.endpoint, path, CreateMode.CREATE_AND_REPLACE) as con:
                con.catalog.create_schema("Extract")
                con.catalog.create_table(table)
                with Inserter(con, table) as ins:
                    ins.add_rows(rows)
                    ins.execute()
            paths[src] = path
    return paths


def _deps(src: str, used: list[tuple[str, str]]) -> str:
    """datasource-dependencies block for the (column, derivation) pairs a sheet uses."""
    out = [_column_decl(src, col) for col in dict.fromkeys(c for c, _ in used)]
    for col, der in dict.fromkeys(used):
        typ = "nominal" if der == "Attribute" else SOURCES[src][col][2]
        out.append(
            f"<column-instance column='[{col}]' derivation='{der}' name='{_local(src, col, der)}' pivot='key' type='{typ}' />"
        )
    return f"<datasource-dependencies datasource='{_ds(src)}'>{''.join(out)}</datasource-dependencies>"


def _title(headline: str, key: str) -> str:
    return (
        "<layout-options><title><formatted-text>"
        f"<run bold='true' fontcolor='{INK}' fontname='Tableau Semibold' fontsize='12'>{escape(headline)}</run>"
        f"<run>Æ&#10;</run><run fontcolor='{INK2}' fontsize='9'>{escape(key)}</run>"
        "</formatted-text></title></layout-options>"
    )


def _sheet_style(hidden_headers: tuple[str, ...] = (), extra: str = "") -> str:
    hide = "".join(f"<format attr='display' field='{f}' value='false' />" for f in hidden_headers)
    return (
        "<style-rule element='worksheet'>"
        "<format attr='font-family' value='Tableau Book' /><format attr='font-size' value='9' />"
        f"<format attr='color' value='{INK2}' />"
        "<format attr='display-field-labels' scope='cols' value='false' />"
        "<format attr='display-field-labels' scope='rows' value='false' /></style-rule>"
        f"<style-rule element='table'><format attr='background-color' value='{PAPER}' /></style-rule>"
        "<style-rule element='gridline'><format attr='line-visibility' value='off' /></style-rule>"
        + (f"<style-rule element='header'>{hide}</style-rule>" if hide else "")
        + extra
    )


def worksheet(
    name: str,
    src: str,
    used: list[tuple[str, str]],
    rows: str,
    cols: str,
    mark: str,
    encodings: str,
    title: str,
    style: str,
    labels: bool = False,
    extra_view: str = "",
) -> str:
    pane_style = "<style-rule element='mark'><format attr='mark-labels-show' value='true' /></style-rule>" if labels else ""
    return (
        f"<worksheet name='{name}'>{title}<table><view>"
        f"<datasources><datasource caption='{src}' name='{_ds(src)}' /></datasources>"
        f"{_deps(src, used)}{extra_view}<aggregation value='true' /></view>"
        f"<style>{style}</style><panes><pane selection-relaxation-option='selection-relaxation-allow'>"
        f"<view><breakdown value='auto' /></view><mark class='{mark}' />"
        f"<encodings>{encodings}</encodings><style>{pane_style}</style></pane></panes>"
        f"<rows>{rows}</rows><cols>{cols}</cols></table><simple-id uuid='{_uid(name)}' /></worksheet>"
    )


SHEETS = ("Growth", "Segments", "Outlook")


def sheets() -> str:
    seg_order = pd.read_csv(PUBLIC / "segments.csv").drop_duplicates("segment").sort_values("segment_order")["segment"].tolist()

    growth = worksheet(
        "Growth",
        "growth",
        [("fiscal_year", "None"), ("measure", "None"), ("growth", "Sum"), ("color_key", "None"), ("label", "None")],
        rows=_inst("growth", "growth", "Sum"),
        cols=f"({_inst('growth', 'fiscal_year')} / {_inst('growth', 'measure')})",
        mark="Bar",
        encodings=f"<color column='{_inst('growth', 'color_key')}' /><text column='{_inst('growth', 'label')}' />",
        title=_title(
            "Revenue grew every year; the same products sold less for three",
            "Comp: products on the shelf in both years (red when falling, teal when rising). Total: all revenue (navy).",
        ),
        style=_sheet_style(),
        labels=True,
    )

    seg_sort = (
        f"<sort class='manual' column='{_inst('segments', 'segment')}' direction='ASC'><dictionary>"
        + "".join(f"<bucket>&quot;{escape(s)}&quot;</bucket>" for s in seg_order)
        + "</dictionary></sort>"
    )
    segments = worksheet(
        "Segments",
        "segments",
        [("segment", "None"), ("measure", "None"), ("share", "Sum"), ("playbook", "Attribute")],
        rows=f"({_inst('segments', 'segment')} / {_inst('segments', 'measure')})",
        cols=_inst("segments", "share", "Sum"),
        mark="Bar",
        encodings=(
            f"<color column='{_inst('segments', 'measure')}' /><tooltip column='{_inst('segments', 'playbook', 'Attribute')}' />"
        ),
        title=_title(
            "SNAP-driven staples: 14% of products, 41% of stock-out losses",
            "Share of products (navy), revenue (teal) and FY2016 stock-out losses (red) by segment.",
        ),
        style=_sheet_style(),
        extra_view=seg_sort,
    )

    weekly = pd.read_csv(PUBLIC / "outlook.csv")["revenue"]
    lo, hi = (weekly.min() // 100_000) * 100_000, -(-weekly.max() // 100_000) * 100_000
    axis = (
        "<style-rule element='axis'>"
        f"<encoding attr='space' class='0' field='{_inst('outlook', 'revenue', 'Sum')}' field-type='quantitative' "
        f"max='{hi:.1f}' min='{lo:.1f}' range-type='fixed' scope='rows' type='space' /></style-rule>"
    )
    outlook = worksheet(
        "Outlook",
        "outlook",
        [("fiscal_week", "None"), ("series", "None"), ("revenue", "Sum")],
        rows=_inst("outlook", "revenue", "Sum"),
        cols=_inst("outlook", "fiscal_week"),
        mark="Line",
        encodings=f"<color column='{_inst('outlook', 'series')}' />",
        title=_title(
            "FY2017 is tracking to $48.7M, up 13.8% on FY2016",
            "Weekly revenue: FY2016 actual (navy), FY2017 actual (teal) and forecast (light teal).",
        ),
        style=_sheet_style(extra=axis),
    )
    return growth + segments + outlook


def _zone_style(background: str = "", border: bool = False, margin: int = 6) -> str:
    fmt = f"<format attr='margin' value='{margin}' />"
    if background:
        fmt += f"<format attr='background-color' value='{background}' />"
    if border:
        fmt += (
            f"<format attr='border-color' value='{RULE}' /><format attr='border-style' value='solid' />"
            "<format attr='border-width' value='1' /><format attr='padding' value='8' />"
        )
    return f"<zone-style>{fmt}</zone-style>"


class _Zones:
    """Hands out zone ids in document order."""

    def __init__(self) -> None:
        self.next_id = 1

    def id(self) -> int:
        self.next_id += 1
        return self.next_id - 1


def _text(z: _Zones, box: tuple[int, int, int, int], runs: str, style: str = "", fixed: int | None = None) -> str:
    x, y, w, h = box
    fx = f" fixed-size='{fixed}' is-fixed='true'" if fixed else ""
    return (
        f"<zone h='{h}' id='{z.id()}'{fx} type-v2='text' w='{w}' x='{x}' y='{y}'>"
        f"<formatted-text>{runs}</formatted-text>{style or _zone_style()}</zone>"
    )


def _sheet(z: _Zones, name: str, box: tuple[int, int, int, int]) -> str:
    x, y, w, h = box
    return (
        f"<zone h='{h}' id='{z.id()}' name='{name}' show-title='true' w='{w}' x='{x}' y='{y}'>"
        f"{_zone_style(background=PAPER, margin=8)}</zone>"
    )


def _kpi_runs(row: pd.Series) -> str:
    return (
        f"<run fontcolor='{INK2}' fontsize='9'>{escape(row['kpi'])}</run><run>Æ&#10;</run>"
        f"<run bold='true' fontcolor='{RED}' fontname='Tableau Bold' fontsize='22'>{escape(row['display'])}</run>"
        f"<run>Æ&#10;</run><run fontcolor='{INK2}' fontsize='8'>{escape(row['note'])}</run>"
    )


def dashboard() -> str:
    """Title, five KPI cards, Growth | Segments, Outlook, footer. Units are 1/100,000ths of the page."""
    kpis = pd.read_csv(PUBLIC / "kpis.csv").sort_values("order")
    z = _Zones()
    root, flow = z.id(), z.id()
    title = _text(
        z,
        (0, 0, 100000, 11000),
        f"<run bold='true' fontcolor='{INK}' fontname='Tableau Bold' fontsize='22'>{TITLE}</run><run>Æ&#10;</run>"
        f"<run fontcolor='{INK2}' fontsize='12'>{escape(SUBTITLE)}</run>",
        fixed=84,
    )
    kpi_row_id = z.id()
    width = 100000 // len(kpis)
    cards = "".join(
        _text(z, (i * width, 11000, width, 15000), _kpi_runs(r), style=_zone_style(CARD, border=True))
        for i, (_, r) in enumerate(kpis.iterrows())
    )
    kpi_row = (
        f"<zone fixed-size='118' h='15000' id='{kpi_row_id}' is-fixed='true' param='horz' type-v2='layout-flow' "
        f"w='100000' x='0' y='11000'>{cards}</zone>"
    )
    mid_id = z.id()
    middle = (
        f"<zone h='38000' id='{mid_id}' param='horz' type-v2='layout-flow' w='100000' x='0' y='26000'>"
        + _sheet(z, "Growth", (0, 26000, 46000, 38000))
        + _sheet(z, "Segments", (46000, 26000, 54000, 38000))
        + "</zone>"
    )
    outlook = _sheet(z, "Outlook", (0, 64000, 100000, 31000))
    footer = _text(z, (0, 95000, 100000, 5000), f"<run fontcolor='{INK2}' fontsize='9'>{escape(FOOTER)}</run>", fixed=34)
    zones = (
        f"<zone h='100000' id='{root}' type-v2='layout-basic' w='100000' x='0' y='0'>"
        f"<zone h='100000' id='{flow}' param='vert' type-v2='layout-flow' w='100000' x='0' y='0'>"
        f"{title}{kpi_row}{middle}{outlook}{footer}</zone></zone>"
    )
    return (
        f"<dashboard name='Dashboard'><style><style-rule element='table'>"
        f"<format attr='background-color' value='{PAPER}' /></style-rule></style>"
        "<size maxheight='820' maxwidth='1200' minheight='820' minwidth='1200' />"
        f"<zones>{zones}</zones><simple-id uuid='{_uid('Dashboard')}' /></dashboard>"
    )


def workbook_xml() -> str:
    cards = (
        "<cards><edge name='left'><strip size='160'><card type='pages' /><card type='filters' />"
        "<card type='marks' /></strip></edge><edge name='top'><strip size='2147483647'><card type='columns' />"
        "</strip><strip size='2147483647'><card type='rows' /></strip><strip size='31'><card type='title' />"
        "</strip></edge></cards>"
    )
    fit = "<zoom type='entire-view' />"
    windows = "".join(
        f"<window class='worksheet' name='{n}'>{cards}<viewpoint>{fit}</viewpoint>"
        f"<simple-id uuid='{_uid('win/' + n)}' /></window>"
        for n in SHEETS
    )
    viewpoints = "".join(f"<viewpoint name='{n}'>{fit}</viewpoint>" for n in SHEETS)
    return (
        "<?xml version='1.0' encoding='utf-8' ?>\n"
        "<workbook original-version='18.1' source-build='2024.1.0 (20241.24.0312.0830)' source-platform='mac' "
        "version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>"
        "<document-format-change-manifest><SheetIdentifierTracking /><WindowsPersistSimpleIdentifiers />"
        "</document-format-change-manifest>"
        f"<datasources>{''.join(datasource_xml(s) for s in SOURCES)}</datasources>"
        f"<worksheets>{sheets()}</worksheets>"
        f"<dashboards>{dashboard()}</dashboards>"
        f"<windows>{windows}<window class='dashboard' maximized='true' name='Dashboard'>"
        f"<viewpoints>{viewpoints}</viewpoints><active id='-1' />"
        f"<simple-id uuid='{_uid('win/Dashboard')}' /></window></windows>"
        "</workbook>"
    )


def build() -> None:
    WORKBOOK.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        extracts = write_extracts(Path(tmp))
        with zipfile.ZipFile(WORKBOOK, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("walmart_revenue_review.twb", workbook_xml())
            # kpis.csv feeds the dashboard's KPI cards when the workbook is built; it isn't a data source.
            for src in SOURCES:
                z.write(PUBLIC / f"{src}.csv", f"Data/public/{src}.csv")
                z.write(extracts[src], f"Data/Extracts/{src}.hyper")
    print(f"Wrote {WORKBOOK}")


if __name__ == "__main__":
    build()
