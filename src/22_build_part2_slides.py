"""Build the 8-slide Konni.39 Final Presentation in both standalone HTML and 16:9 vector PDF.

- Standalone HTML (`reports/Konni39_Part2_Presentation.html`): 16:9 Swiss/Paper cream
  stage with embedded base64 figures, clean navigation bar, and zero speaker-notes drawer.
- Vector 16:9 PDF (`reports/Konni39_Part2_Presentation.pdf`): 960 x 540 pt ReportLab deck
  with embedded figures and crisp tables, dynamically populated from `models/*.json`.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = PROJECT_ROOT / "models"
FIG_DIR = PROJECT_ROOT / "figures"
OUT_HTML = PROJECT_ROOT / "reports" / "Konni39_Part2_Presentation.html"
OUT_PDF = PROJECT_ROOT / "reports" / "Konni39_Part2_Presentation.pdf"
VIEWPORT_CSS_PATH = Path.home() / ".gemini" / "config" / "skills" / "frontend-slides" / "viewport-base.css"


def img_to_data_uri(path: Path) -> str:
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def load_metrics() -> tuple[dict, dict, dict]:
    pos = json.loads((MODELS_DIR / "part2_pos_and_breakeven_summary.json").read_text(encoding="utf-8"))
    f_sum = json.loads((MODELS_DIR / "demand_forecast_summary.json").read_text(encoding="utf-8"))
    opt = json.loads((MODELS_DIR / "part2_assortment_optimization_summary.json").read_text(encoding="utf-8"))
    return pos, f_sum, opt


def build_html(pos: dict, f_sum: dict, opt: dict) -> None:
    v_css = VIEWPORT_CSS_PATH.read_text(encoding="utf-8") if VIEWPORT_CSS_PATH.exists() else ""
    logo_uri = img_to_data_uri(FIG_DIR / "konni39_logo_round.png")
    store_uri = img_to_data_uri(FIG_DIR / "konni39_storefront.jpg")
    f06_uri = img_to_data_uri(FIG_DIR / "06_oct_dec_profit_vs_hurdles.png")
    f07_uri = img_to_data_uri(FIG_DIR / "07_demand_forecast_4way_benchmark.png")
    f08_uri = img_to_data_uri(FIG_DIR / "08_workflow_benchmark_and_6m_cash.png")
    f09_uri = img_to_data_uri(FIG_DIR / "09_sensitivity_tornado.png")

    ov = pos["dataset_overview"]
    b_opt = opt["base_portfolio_optimization"]
    cash_6m = opt["six_month_cash_vs_accrual_summary"]
    t3a = {r["forecaster_name"]: r for r in f_sum["table_3a_benchmark"]}
    f4 = t3a["F4_Shallow_L1_Decision_Tree"]
    f2 = t3a["F2_Naive_Last_Week"]
    over_cut = 100.0 * (f2["overstock_working_capital_tied_vnd"] - f4["overstock_working_capital_tied_vnd"]) / f2["overstock_working_capital_tied_vnd"]

    sku_rows_html = ""
    for s in b_opt["selected_skus"]:
        sku_rows_html += (
            f"<tr><td><b>{s['product_name_en']}</b></td>"
            f"<td>{s['storage_type'].replace('_', ' ')}</td>"
            f"<td>{s['batch_capital_vnd']:,.0f}</td>"
            f"<td>{s['batch_dwell_days']:.1f}d / {s['shelf_life_days']}d</td>"
            f"<td style='color:#1F6E58;font-weight:700;'>+{s['net_cm_30d_vnd']:,.0f}</td></tr>"
        )
    ex = b_opt["excluded_by_cap_or_budget"][0]
    sku_rows_html += (
        f"<tr style='background:#FDF2F0;color:#7F1D1D;'><td>{ex['product_name_en']} <i>(Held Back: 3.5M Cap)</i></td>"
        f"<td>{ex['storage_type']}</td><td>{ex['batch_capital_vnd']:,.0f}</td>"
        f"<td>24.0d / 360d</td><td>+{ex['net_cm_30d_vnd']:,.0f}</td></tr>"
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Konni.39 Nha Trang: Product Selection and Weekly Order Tool</title>
<style>
{v_css}
:root {{
  --stage-bg: #111822;
  --slide-bg: #FAF8F4;
  --ink: #142133;
  --muted: #4D5D70;
  --navy: #162B49;
  --terra: #B84A39;
  --emerald: #1F6E58;
  --border: #DDD6C9;
}}
body {{ margin: 0; background: var(--stage-bg); font-family: "Trebuchet MS", "Segoe UI", sans-serif; }}
.slide {{
  background: var(--slide-bg);
  color: var(--ink);
  padding: 40px 62px 86px;
  box-sizing: border-box;
  display: none;
  flex-direction: column;
  justify-content: space-between;
  width: 100vw;
  height: 100vh;
  overflow: hidden;
}}
.slide.active {{ display: flex; }}
.top-bar {{ display: flex; justify-content: space-between; border-bottom: 2px solid var(--border); padding-bottom: 10px; }}
.kicker {{ font-size: 14px; font-weight: 700; letter-spacing: 1.3px; text-transform: uppercase; color: var(--terra); }}
.meta {{ font-size: 13.5px; font-weight: 700; color: var(--muted); }}
h1 {{ font-family: Georgia, serif; font-size: 36px; color: var(--navy); margin: 10px 0 8px; line-height: 1.18; }}
h2 {{ font-family: Georgia, serif; font-size: 27px; color: var(--navy); margin: 10px 0 12px; line-height: 1.2; }}
.grid-2 {{ display: grid; grid-template-columns: 1.08fr 0.92fr; gap: 24px; align-items: center; flex: 1; }}
.grid-2-wide {{ display: grid; grid-template-columns: 1.25fr 0.75fr; gap: 22px; align-items: center; flex: 1; }}
.card {{ background: #FFFFFF; border: 1.5px solid var(--border); border-radius: 10px; padding: 16px 20px; }}
.card-good {{ background: #EEF6F3; border: 1.5px solid #9EC9BA; border-radius: 10px; padding: 14px 18px; }}
.card-alert {{ background: #FDF2F0; border: 1.5px solid #E2A399; border-radius: 10px; padding: 14px 18px; }}
.kpi-row {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 12px; }}
.kpi {{ background: #FFFFFF; border: 1.5px solid var(--border); border-radius: 9px; padding: 11px 14px; }}
.kpi .num {{ font-size: 22px; font-weight: 800; color: var(--navy); }}
.kpi .lbl {{ font-size: 12.5px; color: var(--muted); margin-top: 3px; }}
table.clean {{ width: 100%; border-collapse: collapse; font-size: 13.5px; background: #FFF; }}
table.clean th {{ background: var(--navy); color: #FFF; text-align: left; padding: 8px 10px; }}
table.clean td {{ border-bottom: 1px solid var(--border); padding: 7px 10px; }}
img.chart {{ width: 100%; max-height: 365px; object-fit: contain; border-radius: 8px; border: 1px solid var(--border); background: #FFF; }}
.deck-nav {{
  position: fixed; bottom: 16px; left: 50%; transform: translateX(-50%);
  background: rgba(20, 33, 51, 0.92); color: #FFF; padding: 8px 18px; border-radius: 24px;
  display: flex; gap: 16px; align-items: center; font-size: 13.5px; z-index: 99;
}}
.deck-nav button {{ background: var(--terra); color: #FFF; border: none; border-radius: 14px; padding: 4px 12px; cursor: pointer; font-weight: 700; }}
</style>
</head>
<body>

<!-- Slide 1 -->
<section class="slide active">
  <div class="top-bar">
    <span class="kicker">MSc Artificial Intelligence for Business | INSA Rouen &amp; NEOMA Business School</span>
    <span class="meta">Supervised by Prof. Aomar Osmani</span>
  </div>
  <div class="grid-2">
    <div>
      <div style="display:flex;align-items:center;gap:14px;margin-bottom:10px;">
        <img src="{logo_uri}" alt="Konni.39" style="width:62px;height:62px;border-radius:50%;border:2px solid var(--border);">
        <div style="font-size:15px;color:var(--muted);font-weight:700;">Group NGUYEN - YANG | Final Project &amp; Store Tool</div>
      </div>
      <h1>Product Selection &amp; Weekly Order Tool for Konni.39 Nha Trang</h1>
      <p style="font-size:16.5px;line-height:1.5;color:#2C3E50;">
        Turning <b>{ov['full_operating_days_count']} continuous days of real POS sales</b> ({ov['full_days_orders']:,} completed receipts) into a simple, offline order tool for our ground-floor shop in Phuoc Long.
      </p>
      <div class="card-good" style="margin-top:14px;font-size:14.5px;line-height:1.45;">
        <b>Two Practical Store Questions Checked With Fixed Python Math:</b><br>
        1. Which 5 to 6 imported Russian items fit our fridge slots, 3.5M VND trial budget, and shelf life?<br>
        2. How much of our Top-20 everyday items should we reorder weekly without locking up extra cash?
      </div>
    </div>
    <div style="text-align:center;">
      <img src="{store_uri}" alt="Konni.39 Storefront" style="width:100%;max-height:370px;object-fit:cover;border-radius:12px;border:2px solid var(--border);">
      <div style="font-size:12.5px;color:var(--muted);margin-top:6px;">Konni.39 Mini-Mart, Phuoc Long Ward, Nha Trang (Observed Storefront)</div>
    </div>
  </div>
</section>

<!-- Slide 2 -->
<section class="slide">
  <div class="top-bar">
    <span class="kicker">1. Store Sales Across 80 Full Operating Days</span>
    <span class="meta">Slide 2 / 8</span>
  </div>
  <h2>December's Rainy Slowdown Shows Why Tight Cash Limits Matter</h2>
  <div class="grid-2-wide">
    <img class="chart" src="{f06_uri}" alt="Monthly Trajectory vs Hurdles">
    <div style="display:flex;flex-direction:column;gap:12px;">
      <div class="card-alert" style="font-size:14px;line-height:1.45;">
        <b>Why Simple Averages Mislead:</b><br>
        • <b>Oct (23d):</b> 47.17M scaled GP (opening surge).<br>
        • <b>Nov (30d):</b> 29.18M GP (slipped below 30.14M to 35.14M economic rent line).<br>
        • <b>Dec 1-27 (27d):</b> 21.50M scaled GP, leaving only <b>+1.37M above 20.14M cash bills</b>.
      </div>
      <div class="card" style="font-size:14px;line-height:1.45;">
        <b>Clean Data &amp; Cost Rules:</b><br>
        • Half-day export (Dec 28) &amp; 3-day opening week kept out of weekly models.<br>
        • Zero customer PII stored; staff wages counted once in fixed cost (0 VND extra per unit).
      </div>
    </div>
  </div>
</section>

<!-- Slide 3 -->
<section class="slide">
  <div class="top-bar">
    <span class="kicker">2. Simple Weekly Demand Tree (Table 3A)</span>
    <span class="meta">Slide 3 / 8</span>
  </div>
  <h2>5-Rule Decision Tree Cuts Unsold Stock Cash by {over_cut:.1f}% vs. Last-Week Ordering</h2>
  <div class="grid-2-wide">
    <img class="chart" src="{f07_uri}" alt="4-Way Forecast Benchmark">
    <div style="display:flex;flex-direction:column;gap:12px;">
      <div class="card-good" style="font-size:13.8px;line-height:1.45;">
        <b>5 Simple Rules (8 Train Weeks -&gt; 3 Test Weeks):</b><br>
        • Slow movers (&le;2.25/wk): order <b>0</b> (use shelf stock).<br>
        • Small staples (2.26-5.75/wk): order <b>3 units/wk</b>.<br>
        • Mid movers (5.76-16.50/wk): order <b>4</b> if 2W median &le;11.25, else <b>12</b>.<br>
        • Core water/drinks (&gt;16.50/wk): order <b>32 units/wk</b>.
      </div>
      <div class="card" style="font-size:13.8px;line-height:1.45;">
        <b>Honest Limit:</b> 46.7% of Test item-weeks have zero sales, keeping WAPE at <b>{f4['global_wape_pct']:.1f}%</b>. The tool drafts orders; the owner checks the backroom first.
      </div>
    </div>
  </div>
</section>

<!-- Slide 4 -->
<section class="slide">
  <div class="top-bar">
    <span class="kicker">3. New Russian Product Selection &amp; Live App Demo</span>
    <span class="meta">Slide 4 / 8</span>
  </div>
  <h2>3.5M VND Cap Picks 6 Profitable Russian Items (+{b_opt['net_incremental_cm_30d_vnd']/1e6:.2f}M VND/30d Net Profit)</h2>
  <div class="kpi-row">
    <div class="kpi"><div class="num">6 / 7 Items</div><div class="lbl">Chilled 2/2 | AC 1/2 | Dry 3/4</div></div>
    <div class="kpi"><div class="num">{b_opt['initial_batch_capital_vnd']:,} VND</div><div class="lbl">1st Batch Cost (Cap: 3.50M)</div></div>
    <div class="kpi"><div class="num">+{b_opt['net_incremental_cm_30d_vnd']:,} VND</div><div class="lbl">30-Day Net Profit (0 Waste)</div></div>
    <div class="kpi"><div class="num">37.3% Conf.</div><div class="lbl">Household -&gt; Care Rule (n=75)</div></div>
  </div>
  <table class="clean">
    <thead><tr><th>Candidate Russian Item (Estimated Quotes)</th><th>Shelf Type</th><th>1st Pack Cost (VND)</th><th>Sell Days / Expiry</th><th>Net 30d Profit (VND)</th></tr></thead>
    <tbody>{sku_rows_html}</tbody>
  </table>
  <div style="font-size:13.2px;color:var(--navy);font-weight:700;margin-top:6px;">
    Live Offline Streamlit Tool: Change fridge slots, budget cap, and test bad-item traps in real time.
  </div>
</section>

<!-- Slide 5 -->
<section class="slide">
  <div class="top-bar">
    <span class="kicker">4. Four-Way Workflow Test &amp; 6-Month Cash Table (Table 3B)</span>
    <span class="meta">Slide 5 / 8</span>
  </div>
  <h2>7/7 Scenarios Feasible &amp; Exact 0-VND Match Between Cash and Profit</h2>
  <div class="grid-2-wide">
    <img class="chart" src="{f08_uri}" alt="Workflow Benchmark and 6M Cash">
    <div style="display:flex;flex-direction:column;gap:12px;">
      <div class="card-good" style="font-size:13.8px;line-height:1.45;">
        <b>Why Store Limits Beat Raw ML &amp; Habit:</b><br>
        • Owner habit &amp; simple margin sheets fail 3 of 7 tests by overfilling the fridge or buying packs that expire.<br>
        • Our constrained tool passes <b>7/7 tests</b> with <b>+{opt['table_3b_workflow_benchmark'][3]['mean_executable_net_cm_30d_vnd']/1e6:.2f}M/mo</b> net profit.
      </div>
      <div class="card" style="font-size:13.8px;line-height:1.45;">
        <b>6-Month Cash Check:</b><br>
        <b>+{cash_6m['six_month_trial_net_cash_vnd']/1e6:.2f}M</b> net cash + <b>{cash_6m['six_month_ending_inventory_vnd']/1e6:.2f}M</b> Month-6 stock = <b>{cash_6m['six_month_trial_accrual_profit_vnd']/1e6:.2f}M</b> accounting profit (<b>0 VND difference</b>).
      </div>
    </div>
  </div>
</section>

<!-- Slide 6 -->
<section class="slide">
  <div class="top-bar">
    <span class="kicker">5. Sensitivity Tornado &amp; Safety Checks</span>
    <span class="meta">Slide 6 / 8</span>
  </div>
  <h2>Store Customer Traffic Drives Risk; All 4 Bad-Item Traps Blocked</h2>
  <div class="grid-2-wide">
    <img class="chart" src="{f09_uri}" alt="Sensitivity Tornado">
    <div style="display:flex;flex-direction:column;gap:10px;">
      <div class="card-alert" style="font-size:13.5px;line-height:1.42;">
        <b>4 Failure Tests Checked Automatically:</b><br>
        • <b>14%-Margin Beer Case:</b> Blocked (&lt;25% min margin).<br>
        • <b>40-Pack / 21d Curd:</b> Blocked (56d to sell &gt; 21d expiry).<br>
        • <b>1.8M Tight Cash Cap:</b> Scales safely to 3 items (1.785M).<br>
        • <b>Zero Demand (0 units):</b> Gives automatic <b>No-Go</b>.
      </div>
      <div class="card" style="font-size:13.5px;line-height:1.42;">
        <b>Tornado Check:</b> A 20% traffic drop turns economic profit negative (-1.34M/mo -&gt; <i>Revise</i>), while the 6-item Russian mix stays steady (Jaccard 0.83-1.00).
      </div>
    </div>
  </div>
</section>

<!-- Slide 7 -->
<section class="slide">
  <div class="top-bar">
    <span class="kicker">6. Vietnam Store Rules, Data Privacy &amp; Weekly Routine</span>
    <span class="meta">Slide 7 / 8</span>
  </div>
  <h2>Practical Weekly Use Within Vietnam Retail &amp; Privacy Rules</h2>
  <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:18px;flex:1;align-items:stretch;">
    <div class="card" style="font-size:14px;line-height:1.48;">
      <h3 style="color:var(--navy);margin-top:0;">1. Imported Food &amp; Fridge</h3>
      • Physical Vietnamese sub-labels (original label intact) per <b>Decree 37/2026/ND-CP</b> + supplier VAT invoices.<br><br>
      • Daily <b>2-8°C</b> fridge checks for cheese and salami, plus immediate write-off after power cuts.<br><br>
      • All quotes checked in landed VAT-inclusive VND.
    </div>
    <div class="card" style="font-size:14px;line-height:1.48;">
      <h3 style="color:var(--navy);margin-top:0;">2. Privacy &amp; Data Labels</h3>
      • Local laws: <b>Law 91/2025/QH15 &amp; Decree 356/2025/ND-CP</b> (replaced Decree 13/2023 on Jan 1, 2026); voluntary EU GDPR minimization.<br><br>
      • Raw SAPO files stay offline; customer names and phones removed.<br><br>
      • Clear <i>Observed / Estimated / Simulated</i> tags + fixed Python math.
    </div>
    <div class="card-good" style="font-size:14px;line-height:1.48;">
      <h3 style="color:var(--emerald);margin-top:0;">3. Free SAPO &amp; Owner Control</h3>
      • Bank-bundled SAPO tier (<b>0 VND/mo</b>) has no live API or expiry check.<br><br>
      • Running cost: <b>0 VND/mo</b> software fee + ~15-20 min weekly CSV check.<br><br>
      • <b>Owner Decides:</b> Tool suggests options &amp; saves edits; owner approves every order.
    </div>
  </div>
</section>

<!-- Slide 8 -->
<section class="slide">
  <div class="top-bar">
    <span class="kicker">7. Final Store Decision &amp; Four-Week Trial Rules</span>
    <span class="meta">Slide 8 / 8</span>
  </div>
  <h2>Conditional Pilot Go ({b_opt['initial_batch_capital_vnd']/1e6:.2f}M Batch / {b_opt['trial_budget_cap_vnd']/1e6:.2f}M Cap) With 4-Week Stop Rules</h2>
  <div class="grid-2">
    <div class="card-good" style="font-size:14.2px;line-height:1.48;">
      <h3 style="color:var(--emerald);margin-top:0;">Store Decision Across Both Sales Levels</h3>
      • <b>80-Day Baseline (Conditional Pilot Go):</b> 6 Russian items ({b_opt['initial_batch_capital_vnd']:,} VND first batch) lift monthly GP from <b>{b_opt['store_80d_base_gp_30d_vnd']/1e6:.2f}M -&gt; {b_opt['projected_80d_plus_trial_gp_30d_vnd']/1e6:.2f}M VND</b>, clearing our 32.64M midpoint rent target (+{b_opt['projected_80d_econ_profit_mid12_5m_vnd']/1e6:.2f}M/mo).<br><br>
      • <b>December Rainy Slowdown (Revise to Capped Trial):</b> Under {b_opt['december_trough_base_gp_30d_vnd']/1e6:.2f}M December GP with cautious stress (-30% demand &amp; +5% cost), the re-checked 6-item batch ({b_opt['december_trough_batch_capital_vnd']:,} VND, inside 3.50M cap) adds +{b_opt['december_trough_net_inc_cm_30d_vnd']/1e6:.2f}M -&gt; {b_opt['december_trough_projected_gp_30d_vnd']/1e6:.2f}M GP, tripling our cash cushion above 20.14M bills while we work on winter footfall.
    </div>
    <div class="card" style="font-size:14.2px;line-height:1.48;">
      <h3 style="color:var(--navy);margin-top:0;">3 Trial Gates Before Ordering Batch 2</h3>
      <b>Gate 1 (Week 0, Supplier Invoices):</b> Check real supplier invoices for landed VND cost, pack size, Vietnamese sub-labels, and &ge;35d chilled shelf life.<br><br>
      <b>Gate 2 (Weeks 1-2, Chilled Sales Stop Rule):</b> Stop chilled reorders right away if 14-day sales stay below 50% of first pack (&lt;8 packs).<br><br>
      <b>Gate 3 (Weeks 1-4, Shelf Display &amp; Edit Log):</b> Test personal-care items next to household staples and review saved owner edits before Month-2 cash.
    </div>
  </div>
</section>

<div class="deck-nav">
  <button onclick="go(-1)">&larr; Prev</button>
  <span id="cnt">1 / 8</span>
  <button onclick="go(1)">Next &rarr;</button>
</div>

<script>
let idx = 0;
const slides = document.querySelectorAll('.slide');
function show(n) {{
  idx = (n + slides.length) % slides.length;
  slides.forEach((s, i) => s.classList.toggle('active', i === idx));
  document.getElementById('cnt').textContent = (idx + 1) + ' / ' + slides.length;
}}
function go(d) {{ show(idx + d); }}
document.addEventListener('keydown', e => {{
  if (e.key === 'ArrowRight' || e.key === ' ') go(1);
  if (e.key === 'ArrowLeft') go(-1);
}});
</script>
</body>
</html>
"""
    html = html.replace("\u2014", "-").replace("\u2013", "-")
    OUT_HTML.write_text(html, encoding="utf-8")
    print(f"Built {OUT_HTML} ({OUT_HTML.stat().st_size:,} bytes)")


def build_pdf(pos: dict, f_sum: dict, opt: dict) -> None:
    """Render matching 8-slide 16:9 vector PDF (960 x 540 pt)."""
    pw, ph = 960.0, 540.0
    c = canvas.Canvas(str(OUT_PDF), pagesize=(pw, ph))

    bg = colors.HexColor("#FAF8F4")
    ink = colors.HexColor("#142133")
    muted = colors.HexColor("#4D5D70")
    navy = colors.HexColor("#162B49")
    terra = colors.HexColor("#B84A39")
    border = colors.HexColor("#DDD6C9")
    good_bg = colors.HexColor("#EEF6F3")
    alert_bg = colors.HexColor("#FDF2F0")

    styles = getSampleStyleSheet()
    s_body = ParagraphStyle("B", parent=styles["Normal"], fontName="Helvetica", fontSize=11.0, leading=15.0, textColor=ink)
    s_sm = ParagraphStyle("S", parent=s_body, fontSize=9.8, leading=13.4)
    s_th = ParagraphStyle("TH", parent=s_body, fontName="Helvetica-Bold", fontSize=9.5, leading=12.0, textColor=colors.white)
    s_td = ParagraphStyle("TD", parent=s_body, fontName="Helvetica", fontSize=9.3, leading=11.8, textColor=ink)

    def chrome(kicker: str, meta: str, title: str | None) -> None:
        c.setFillColor(bg)
        c.rect(0, 0, pw, ph, fill=1, stroke=0)
        c.setFont("Helvetica-Bold", 9.5)
        c.setFillColor(terra)
        c.drawString(42, ph - 32, kicker.upper())
        c.setFillColor(muted)
        c.drawRightString(pw - 42, ph - 32, meta)
        c.setStrokeColor(border)
        c.setLineWidth(1.2)
        c.line(42, ph - 42, pw - 42, ph - 42)
        if title:
            c.setFont("Times-Bold", 20.5)
            c.setFillColor(navy)
            c.drawString(42, ph - 74, title)
        c.setFont("Helvetica", 8.5)
        c.setFillColor(muted)
        c.drawString(42, 18, "Konni.39 Nha Trang | Group NGUYEN - YANG | MSc AI4B (INSA Rouen & NEOMA Business School)")
        c.drawRightString(pw - 42, 18, "Supervised by Prof. Aomar Osmani")

    def draw_box(x: float, y: float, w: float, h: float, html_txt: str, fill=colors.white, st_col=border, style=s_sm) -> None:
        c.setFillColor(fill)
        c.setStrokeColor(st_col)
        c.setLineWidth(1.1)
        c.roundRect(x, y, w, h, 7, fill=1, stroke=1)
        p = Paragraph(html_txt, style)
        _, ph_used = p.wrap(w - 24, h - 18)
        p.drawOn(c, x + 12, y + h - 12 - ph_used)

    def draw_img_fit(path: Path, x: float, y: float, max_w: float, max_h: float) -> None:
        ir = ImageReader(str(path))
        iw, ih = ir.getSize()
        scale = min(max_w / iw, max_h / ih)
        dw, dh = iw * scale, ih * scale
        dx = x + (max_w - dw) / 2
        dy = y + (max_h - dh) / 2
        c.setFillColor(colors.white)
        c.setStrokeColor(border)
        c.roundRect(dx - 3, dy - 3, dw + 6, dh + 6, 5, fill=1, stroke=1)
        c.drawImage(ir, dx, dy, width=dw, height=dh, preserveAspectRatio=True, mask="auto")

    ov = pos["dataset_overview"]
    b_opt = opt["base_portfolio_optimization"]
    cash_6m = opt["six_month_cash_vs_accrual_summary"]
    t3a = {r["forecaster_name"]: r for r in f_sum["table_3a_benchmark"]}
    f4 = t3a["F4_Shallow_L1_Decision_Tree"]
    f2 = t3a["F2_Naive_Last_Week"]
    over_cut = 100.0 * (f2["overstock_working_capital_tied_vnd"] - f4["overstock_working_capital_tied_vnd"]) / f2["overstock_working_capital_tied_vnd"]

    # Slide 1
    chrome("MSc AI4B | INSA Rouen & NEOMA Business School", "Supervised by Prof. Aomar Osmani | Slide 1 / 8", None)
    draw_img_fit(FIG_DIR / "konni39_logo_round.png", 42, ph - 122, 58, 58)
    c.setFont("Helvetica-Bold", 11.5)
    c.setFillColor(muted)
    c.drawString(112, ph - 98, "Group NGUYEN - YANG  |  Final Project & Store Order Tool")
    p_t1 = Paragraph(
        "<b>Product Selection &amp; Weekly Order Tool for Konni.39 Nha Trang</b>",
        ParagraphStyle("T1", parent=s_body, fontName="Times-Bold", fontSize=25, leading=30, textColor=navy),
    )
    _, h_t1 = p_t1.wrap(480, 120)
    p_t1.drawOn(c, 42, ph - 140 - h_t1)
    p_sub1 = Paragraph(
        f"Turning <b>{ov['full_operating_days_count']} continuous full days of real POS sales</b> "
        f"({ov['full_days_orders']:,} completed receipts, {ov['full_days_net_revenue_vnd']:,} VND net sales) "
        "into a simple, offline order tool for our ground-floor shop in Phuoc Long.",
        s_body,
    )
    _, h_s1 = p_sub1.wrap(475, 90)
    p_sub1.drawOn(c, 42, ph - 245 - h_s1)
    draw_box(
        42,
        54,
        475,
        118,
        "<b>Two Practical Store Questions Checked With Fixed Python Math:</b><br/>"
        "1. <b>New Product Trial:</b> Pick 5 to 6 imported Russian items within our fridge slots, 3.5M VND trial budget, and shelf life.<br/>"
        "2. <b>Weekly Core Reordering:</b> Forecast Top-20 weekly demand with a simple 5-rule tree while keeping the shop owner in control.",
        fill=good_bg,
        st_col=colors.HexColor("#9EC9BA"),
    )
    draw_img_fit(FIG_DIR / "konni39_storefront.jpg", 545, 58, 373, 395)
    c.showPage()

    # Slide 2
    chrome("1. Store Sales Across 80 Full Operating Days", "Slide 2 / 8", "December's Rainy Slowdown Shows Why Tight Cash Limits Matter")
    draw_img_fit(FIG_DIR / "06_oct_dec_profit_vs_hurdles.png", 42, 54, 555, 388)
    draw_box(
        615,
        248,
        303,
        190,
        "<b>Three Months of Store Sales:</b><br/>"
        "• <b>Oct (23d):</b> 47.17M scaled GP (opening surge).<br/>"
        "• <b>Nov (30d):</b> 29.18M GP (below 30.14M to 35.14M economic rent line).<br/>"
        "• <b>Dec 1-27 (27d):</b> 21.50M scaled GP, leaving only <b>+1.37M above 20.14M cash bills</b>.<br/>"
        "• Shows why we cannot gamble large cash on slow or short-dated stock.",
        fill=alert_bg,
        st_col=colors.HexColor("#E2A399"),
    )
    draw_box(
        615,
        54,
        303,
        178,
        "<b>Clean Data &amp; Cost Rules:</b><br/>"
        "• Half-day Dec 28 export &amp; 3-day opening week kept out of weekly models.<br/>"
        "• Zero customer PII stored; staff IDs anonymized.<br/>"
        "• Shift wages counted once inside fixed cost (0 VND extra wage per unit).",
    )
    c.showPage()

    # Slide 3
    chrome("2. Simple Weekly Demand Tree (Table 3A)", "Slide 3 / 8", f"5-Rule Decision Tree Cuts Unsold Stock Cash by {over_cut:.1f}% vs. Last-Week")
    draw_img_fit(FIG_DIR / "07_demand_forecast_4way_benchmark.png", 42, 54, 560, 388)
    draw_box(
        618,
        226,
        300,
        212,
        "<b>5 Simple Rules (8 Train -&gt; 3 Test Weeks):</b><br/>"
        "• Slow items (&le;2.25/wk): order <b>0</b> (use shelf stock).<br/>"
        "• Small staples (2.26-5.75/wk): order <b>3 units/wk</b>.<br/>"
        "• Mid movers (5.76-16.50/wk): order <b>4</b> if 2W median &le;11.25, else <b>12</b>.<br/>"
        "• Core water/drinks (&gt;16.50/wk): order <b>32 units/wk</b>.<br/>"
        f"• Tied overstock cash drops from <b>{f2['overstock_working_capital_tied_vnd']/1e6:.2f}M to {f4['overstock_working_capital_tied_vnd']/1e6:.2f}M VND</b>.",
        fill=good_bg,
        st_col=colors.HexColor("#9EC9BA"),
    )
    draw_box(
        618,
        54,
        300,
        156,
        "<b>Honest Model Limit:</b><br/>"
        f"46.7% of Test item-weeks have zero sales, keeping item-level WAPE at <b>{f4['global_wape_pct']:.1f}%</b>. "
        "Tree outputs are weekly draft numbers checked and edited by the owner.",
    )
    c.showPage()

    # Slide 4
    chrome("3. New Russian Product Selection & Live App Demo", "Slide 4 / 8", f"3.5M VND Cap Picks 6 Russian Items (+{b_opt['net_incremental_cm_30d_vnd']/1e6:.2f}M VND/30d Net Profit)")
    kpis = [
        ("6 / 7 Items", "Chilled 2/2 | AC 1/2 | Dry 3/4"),
        (f"{b_opt['initial_batch_capital_vnd']:,} VND", "1st Batch Cost (Cap: 3.50M)"),
        (f"+{b_opt['net_incremental_cm_30d_vnd']:,} VND", "30-Day Net Profit (0 Waste)"),
        ("37.3% Holdout", "Household -> Care Rule (n=75)"),
    ]
    for idx_k, (num_txt, lbl_txt) in enumerate(kpis):
        kx = 42 + idx_k * 223
        draw_box(kx, 372, 210, 68, f"<font size='14'><b>{num_txt}</b></font><br/><font color='#4D5D70'>{lbl_txt}</font>")

    t_rows = [
        [
            Paragraph("Candidate Russian Item (Estimated Quote)", s_th),
            Paragraph("Shelf Type", s_th),
            Paragraph("1st Pack Cost", s_th),
            Paragraph("Sell Days / Expiry", s_th),
            Paragraph("Net 30d Profit", s_th),
            Paragraph("Tool Decision", s_th),
        ]
    ]
    for s in b_opt["selected_skus"]:
        t_rows.append(
            [
                Paragraph(f"<b>{s['product_name_en']}</b>", s_td),
                Paragraph(s["storage_type"].replace("_", " "), s_td),
                Paragraph(f"{s['batch_capital_vnd']:,.0f} VND", s_td),
                Paragraph(f"{s['batch_dwell_days']:.1f}d / {s['shelf_life_days']}d", s_td),
                Paragraph(f"<b>+{s['net_cm_30d_vnd']:,.0f} VND</b>", s_td),
                Paragraph("<font color='#1F6E58'><b>Picked for Trial</b></font>", s_td),
            ]
        )
    ex = b_opt["excluded_by_cap_or_budget"][0]
    t_rows.append(
        [
            Paragraph(ex["product_name_en"], s_td),
            Paragraph(ex["storage_type"], s_td),
            Paragraph(f"{ex['batch_capital_vnd']:,.0f} VND", s_td),
            Paragraph("24.0d / 360d", s_td),
            Paragraph(f"+{ex['net_cm_30d_vnd']:,.0f} VND", s_td),
            Paragraph("<font color='#B84A39'><b>Held Back (3.5M Cap)</b></font>", s_td),
        ]
    )
    tbl = Table(t_rows, colWidths=[265, 85, 115, 110, 125, 176])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), navy),
                ("BACKGROUND", (0, -1), (-1, -1), alert_bg),
                ("GRID", (0, 0), (-1, -1), 0.5, border),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    _, th_used = tbl.wrap(876, 280)
    tbl.drawOn(c, 42, 355 - th_used)
    c.setFont("Helvetica-Bold", 10.5)
    c.setFillColor(navy)
    c.drawString(42, 54, "Live Offline Streamlit Tool: Change fridge slots, budget cap, and test bad-item traps with local sign-off log.")
    c.showPage()

    # Slide 5
    chrome("4. Four-Way Workflow Test & 6-Month Cash Table", "Slide 5 / 8", "7/7 Scenarios Feasible & Exact 0-VND Match Between Cash and Profit")
    draw_img_fit(FIG_DIR / "08_workflow_benchmark_and_6m_cash.png", 42, 54, 560, 388)
    draw_box(
        618,
        232,
        300,
        206,
        "<b>4-Way Workflow Comparison (Table 3B):</b><br/>"
        "• Owner habit &amp; simple margin sheets fail 3 of 7 scenarios by overfilling fridge slots or buying expiring packs.<br/>"
        "• Unconstrained ML breaks tight cash caps.<br/>"
        f"• Our store tool passes <b>7/7 scenarios</b> with <b>+{opt['table_3b_workflow_benchmark'][3]['mean_executable_net_cm_30d_vnd']/1e6:.2f}M/mo</b> net profit.",
        fill=good_bg,
        st_col=colors.HexColor("#9EC9BA"),
    )
    draw_box(
        618,
        54,
        300,
        162,
        "<b>6-Month Cash vs. Profit Check:</b><br/>"
        f"<b>+{cash_6m['six_month_trial_net_cash_vnd']/1e6:.2f}M</b> net cash + <b>{cash_6m['six_month_ending_inventory_vnd']/1e6:.2f}M</b> Month-6 shelf stock = "
        f"<b>{cash_6m['six_month_trial_accrual_profit_vnd']/1e6:.2f}M</b> accounting profit (<b>0 VND difference</b>; non-cash opportunity rent kept out of bank cash).",
    )
    c.showPage()

    # Slide 6
    chrome("5. Sensitivity Tornado & Safety Checks", "Slide 6 / 8", "Store Customer Traffic Drives Risk; All 4 Bad-Item Traps Blocked")
    draw_img_fit(FIG_DIR / "09_sensitivity_tornado.png", 42, 54, 560, 388)
    draw_box(
        618,
        228,
        300,
        210,
        "<b>4 Bad-Item &amp; Cash Traps Blocked:</b><br/>"
        "• <b>14%-Margin Beer Case:</b> Blocked (&lt;25% margin rule).<br/>"
        "• <b>40-Pack / 21d Curd:</b> Blocked (56d to sell &gt; 21d expiry).<br/>"
        "• <b>1.8M Tight Cash Cap:</b> Scales safely to 3 items (1.785M).<br/>"
        "• <b>Zero Demand (0 units):</b> Gives full <b>No-Go</b>.",
        fill=alert_bg,
        st_col=colors.HexColor("#E2A399"),
    )
    draw_box(
        618,
        54,
        300,
        158,
        "<b>Sensitivity &amp; Mix Stability:</b><br/>"
        "Everyday store traffic (+-20% = 12.71M swing) drives risk: -20% traffic turns midpoint economic profit to <b>-1.34M/mo (Revise)</b>, while the 6-item mix stays steady (Jaccard 0.83-1.00).",
    )
    c.showPage()

    # Slide 7
    chrome("6. Vietnam Store Rules, Data Privacy & Weekly Routine", "Slide 7 / 8", "Practical Weekly Use Within Vietnam Retail & Privacy Rules")
    draw_box(
        42,
        62,
        278,
        374,
        "<font size='12' color='#162B49'><b>1. Imported Food &amp; Fridge</b></font><br/><br/>"
        "• Physical Vietnamese sub-labels (original label intact) per <b>Decree 37/2026/ND-CP</b> + valid distributor VAT invoices.<br/><br/>"
        "• Daily <b>2-8°C</b> fridge checks for cheese and salami, with immediate write-off after power cuts.<br/><br/>"
        "• All quotes checked in landed VAT-inclusive VND (foreign-currency or pre-VAT quotes rejected).<br/><br/>"
        "• Practical store check only, not legal or tax advice.",
    )
    draw_box(
        341,
        62,
        278,
        374,
        "<font size='12' color='#162B49'><b>2. Privacy &amp; Data Labels</b></font><br/><br/>"
        "• Local laws: <b>Law 91/2025/QH15 &amp; Decree 356/2025/ND-CP</b> (replaced Decree 13/2023 on Jan 1, 2026); voluntary EU GDPR minimization.<br/><br/>"
        "• Raw SAPO files stay offline; customer names and phones removed before analysis.<br/><br/>"
        "• Only public statistics &amp; direct wholesale quotes used.<br/><br/>"
        "• Clear <i>Observed / Estimated / Simulated</i> tags + fixed Python math.",
    )
    draw_box(
        640,
        62,
        278,
        374,
        "<font size='12' color='#1F6E58'><b>3. Free SAPO &amp; Owner Control</b></font><br/><br/>"
        "• Free bank-bundled SAPO tier (<b>0 VND/mo</b>) has no live API or pack-expiry check.<br/><br/>"
        "• Tool running cost: <b>0 VND/mo</b> software/API fee + ~15-20 min/wk owner CSV export &amp; fridge check.<br/><br/>"
        "• Falls back to last week's order if a script fails.<br/><br/>"
        "• <b>Owner Decides:</b> Tool suggests options &amp; logs edits; owner approves every order and payment.",
        fill=good_bg,
        st_col=colors.HexColor("#9EC9BA"),
    )
    c.showPage()

    # Slide 8
    chrome(
        "7. Final Store Decision & Four-Week Trial Rules",
        "Slide 8 / 8",
        f"Conditional Pilot Go ({b_opt['initial_batch_capital_vnd']/1e6:.2f}M Batch / {b_opt['trial_budget_cap_vnd']/1e6:.2f}M Cap) With 4-Week Stop Rules",
    )
    draw_box(
        42,
        62,
        425,
        374,
        "<font size='12.5' color='#1F6E58'><b>Store Decision Across Both Sales Levels</b></font><br/><br/>"
        "• <b>80-Day Baseline (Conditional Pilot Go):</b><br/>"
        f"6 Russian items ({b_opt['initial_batch_capital_vnd']:,} VND first batch) lift 30-day store GP from "
        f"<b>{b_opt['store_80d_base_gp_30d_vnd']/1e6:.2f}M to {b_opt['projected_80d_plus_trial_gp_30d_vnd']/1e6:.2f}M VND</b>, "
        f"clearing our 32.64M midpoint rent target (<b>+{b_opt['projected_80d_econ_profit_mid12_5m_vnd']/1e6:.2f}M/mo</b> economic profit).<br/><br/>"
        "• <b>December Rainy Slowdown (Revise to Capped Trial):</b><br/>"
        f"Under {b_opt['december_trough_base_gp_30d_vnd']/1e6:.2f}M December GP with cautious stress (-30% demand &amp; +5% cost), "
        f"the re-checked 6-item batch (<b>{b_opt['december_trough_batch_capital_vnd']:,} VND</b>, inside 3.50M cap) adds "
        f"+{b_opt['december_trough_net_inc_cm_30d_vnd']/1e6:.2f}M to reach {b_opt['december_trough_projected_gp_30d_vnd']/1e6:.2f}M GP, "
        "more than tripling our cash cushion above 20.14M bills while we work on broader winter traffic.",
        fill=good_bg,
        st_col=colors.HexColor("#9EC9BA"),
    )
    draw_box(
        491,
        62,
        427,
        374,
        "<font size='12.5' color='#162B49'><b>3 Trial Gates Before Ordering Batch 2</b></font><br/><br/>"
        "• <b>Gate 1 (Week 0, Paper Supplier Invoices):</b><br/>"
        "Check real distributor invoices for landed VND cost, pack size, Vietnamese sub-labels, and &ge;35-day chilled shelf life (<i>No-Go</i> if failed).<br/><br/>"
        "• <b>Gate 2 (Weeks 1-2, Chilled Sales Stop Rule):</b><br/>"
        "Stop chilled cheese and sausage reorders right away if 14-day POS sales stay under 50% of first pack (&lt;8 packs).<br/><br/>"
        "• <b>Gate 3 (Weeks 1-4, Shelf Display &amp; Edit Log):</b><br/>"
        "Place travel-size personal-care items next to household staples (37.3% holdout confidence) and review saved owner edits before Month-2 cash.",
    )
    c.showPage()
    c.save()
    print(f"Built {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes)")


if __name__ == "__main__":
    p_m, f_m, o_m = load_metrics()
    build_html(p_m, f_m, o_m)
    build_pdf(p_m, f_m, o_m)
