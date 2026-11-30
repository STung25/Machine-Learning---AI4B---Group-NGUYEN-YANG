"""Build a clean, plain-spoken A4 PDF report for the Konni.39 Individual Data Analysis."""

from __future__ import annotations

import shutil
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT_ROOT = Path("Konni39_Data_Analysis_Report.pdf")
OUT_REPORTS = Path("reports/Konni39_Data_Analysis_Report.pdf")

NAVY = colors.HexColor("#1E293B")
SLATE = colors.HexColor("#475569")
INK = colors.HexColor("#111827")
RULE = colors.HexColor("#CBD5E1")
BG_SOFT = colors.HexColor("#F8FAFC")


def build_styles():
    base = getSampleStyleSheet()
    return {
        "kicker": ParagraphStyle(
            "kicker",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            textColor=SLATE,
            spaceAfter=3,
        ),
        "title": ParagraphStyle(
            "title",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=17.5,
            leading=21,
            textColor=INK,
            alignment=TA_LEFT,
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "subtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.8,
            leading=13.5,
            textColor=SLATE,
            spaceAfter=8,
        ),
        "h1": ParagraphStyle(
            "h1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=12.5,
            leading=15.5,
            textColor=NAVY,
            spaceBefore=10,
            spaceAfter=4,
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=13.5,
            textColor=NAVY,
            spaceBefore=6,
            spaceAfter=3,
        ),
        "body": ParagraphStyle(
            "body",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.6,
            leading=13.8,
            textColor=INK,
            spaceAfter=5,
        ),
        "bullet": ParagraphStyle(
            "bullet",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13.5,
            textColor=INK,
            leftIndent=12,
            firstLineIndent=-8,
            spaceAfter=4,
        ),
        "th": ParagraphStyle(
            "th",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.6,
            leading=11,
            textColor=colors.white,
        ),
        "td": ParagraphStyle(
            "td",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11.4,
            textColor=INK,
        ),
        "td_bold": ParagraphStyle(
            "td_bold",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11.4,
            textColor=NAVY,
        ),
    }


def header_footer(canvas, doc):
    canvas.saveState()
    w, h = A4
    if doc.page > 1:
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(SLATE)
        canvas.drawString(18 * mm, h - 11 * mm, "Konni.39 Nha Trang — Individual Data Analysis Report")
        canvas.drawRightString(w - 18 * mm, h - 11 * mm, "MSc AI4B (INSA Rouen – NEOMA)")
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.5)
        canvas.line(18 * mm, h - 13 * mm, w - 18 * mm, h - 13 * mm)

    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(18 * mm, 13 * mm, w - 18 * mm, 13 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(SLATE)
    canvas.drawString(18 * mm, 8.5 * mm, "Konni.39 SAPO POS & Cost Catalog (Oct 9 – Nov 21, 2026)")
    canvas.drawRightString(w - 18 * mm, 8.5 * mm, f"Page {doc.page}")
    canvas.restoreState()


def main() -> None:
    st = build_styles()
    doc = SimpleDocTemplate(
        str(OUT_ROOT),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=17 * mm,
        bottomMargin=17 * mm,
        title="Konni.39 Nha Trang — Individual Data Analysis Report",
        author="Konni.39 Store Owner (MSc AI4B)",
    )

    story = []

    # --- CLEAN ACADEMIC HEADER ---
    story.append(Paragraph("MSc AI4B (INSA Rouen – NEOMA)  |  Machine Learning & Deep Learning (Prof. Aomar Osmani)", st["kicker"]))
    story.append(Paragraph("Sales & Gross Margin Analysis: Konni.39 Nha Trang", st["title"]))
    story.append(Paragraph("Individual Data Analysis Report  •  Data Period: October 9 – November 21, 2026 (44 Days)", st["subtitle"]))
    story.append(HRFlowable(width="100%", thickness=1.0, color=NAVY, spaceAfter=8))

    # --- SECTION 1 ---
    story.append(Paragraph("1. Store Background & What I Wanted to Find Out", st["h1"]))
    story.append(
        Paragraph(
            "I run a convenience store called <b>Konni.39</b> in Nha Trang, Vietnam, selling Japanese daily goods, drinks, snacks, and household items. "
            "We opened on October 9, 2026, and in our first 44 days (until November 21 at 16:44), the store made <b>266.6 million VND</b> (266,560,539 VND) "
            "in net sales across <b>1,769 paid orders</b> (4,544 item lines across 971 unique products), leaving <b>58.4 million VND</b> (58,387,817 VND) "
            "in gross profit (<b>21.9%</b> blended gross margin). Russian shoppers accounted for <b>70.5%</b> of our orders (1,248 orders; 72.8% of revenue).",
            st["body"],
        )
    )
    story.append(
        Paragraph(
            "As the owner, looking only at daily cash in the register does not tell me which products actually pay the rent. Using our POS records, I wanted to answer four practical questions:",
            st["body"],
        )
    )
    for q in [
        "• <b>Q1 (Category Margin):</b> Which categories actually bring in gross profit rather than just high revenue?",
        "• <b>Q2 (Peak Hours):</b> Which hours and days are truly busy on a normal week, versus one-off opening-day traffic?",
        "• <b>Q3 (Customer Value):</b> How much do Russian customers contribute to our orders and average basket size?",
        "• <b>Q4 (Top Products):</b> Which Top-10 products drive sales volume versus real gross profit?",
    ]:
        story.append(Paragraph(q, st["bullet"]))

    # --- SECTION 2 ---
    story.append(Paragraph("2. Why I Used My Own Store Data (and Local Python)", st["h1"]))
    story.append(
        Paragraph(
            "<b>Why Real Store Data Instead of Public Datasets:</b> Most public retail datasets (such as the UCI <i>Online Retail</i> dataset) record prices and quantities "
            "but omit <b>import costs</b>. Without cost data, I can only see revenue—not whether an item actually leaves a margin. By exporting both our "
            "<b>SAPO POS sales</b> and our <b>product import cost list</b>, I could calculate real gross profit and gross margin % for every category and item.",
            st["body"],
        )
    )
    story.append(
        Paragraph(
            "<b>Why Local Python Instead of Tableau Public:</b> I processed the files locally in <b>Python (pandas)</b> instead of uploading them to Tableau Public. "
            "As discussed in Course 2, anything uploaded to Tableau Public is public and downloadable, which would expose my store's supplier margins and customer phone numbers. "
            "Running Python offline keeps raw files private and makes every calculation repeatable.",
            st["body"],
        )
    )

    prov_rows = [
        [Paragraph("<b>File / Table</b>", st["th"]), Paragraph("<b>Source & Size</b>", st["th"]), Paragraph("<b>What One Row Means & Privacy</b>", st["th"])],
        [
            Paragraph("Raw POS Export<br/><i>Konni39_SAPO_1xlsx.xlsx</i>", st["td"]),
            Paragraph("SAPO POS (Oct 9 – Nov 21, 2026)<br/>4,693 raw lines × 18 columns", st["td"]),
            Paragraph("Original store export kept offline in <i>data/raw/</i>.", st["td"]),
        ],
        [
            Paragraph("Raw Cost List<br/><i>Product import price...csv</i>", st["td"]),
            Paragraph("SAPO inventory cost export<br/>1,364 products × 33 columns", st["td"]),
            Paragraph("1,340 items with positive cost + 24 verified 0 VND promo items.", st["td"]),
        ],
        [
            Paragraph("Clean Item Table<br/><i>sapo_clean.csv</i>", st["td"]),
            Paragraph("Saved in <i>data/clean/</i><br/>4,544 clean lines × 27 columns", st["td"]),
            Paragraph("<b>1 row = 1 item line inside an order.</b> Names, phones & emails removed (GDPR).", st["td"]),
        ],
        [
            Paragraph("Clean Order Table<br/><i>sapo_orders_summary.csv</i>", st["td"]),
            Paragraph("Saved in <i>data/clean/</i><br/>1,769 paid orders", st["td"]),
            Paragraph("<b>1 row = 1 paid order.</b> Used for basket size (Mean 151k vs. Median 62k) & segments.", st["td"]),
        ],
    ]
    prov_tbl = Table(prov_rows, colWidths=[44 * mm, 58 * mm, 72 * mm])
    prov_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_SOFT]),
                ("BOX", (0, 0), (-1, -1), 0.5, RULE),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, RULE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(prov_tbl)

    # --- SECTION 3 ---
    story.append(PageBreak())
    story.append(Paragraph("3. How I Cleaned the Data (Six-Dimension Audit)", st["h1"]))
    story.append(
        Paragraph(
            "I ran the work in three simple Python scripts: <i>01_inspect.py</i> checks file shapes and missing values; "
            "<i>02_clean_and_enrich.py</i> cleans errors, deletes personal details (GDPR), matches import costs, and writes a cleaning log "
            "(<i>data_quality_cleaning_report.md</i>); and <i>03_eda_visualizations.py</i> / <i>09_scatter_russian_vs_vietnamese.py</i> plot the clean tables.",
            st["body"],
        )
    )

    audit_rows = [
        [Paragraph("<b>Check</b>", st["th"]), Paragraph("<b>What I Found in Raw SAPO Export</b>", st["th"]), Paragraph("<b>Count</b>", st["th"]), Paragraph("<b>How I Handled It</b>", st["th"])],
        [Paragraph("1. Validity", st["td_bold"]), Paragraph("Cancelled (5), qty <= 0 (49), price <= 0 (5), and 0 VND orders (92 lines / 54 orders; some overlap)", st["td"]), Paragraph("146 lines", st["td"]), Paragraph("Removed invalid and 0 VND lines so only paid sales remain.", st["td"]),],
        [Paragraph("2. Accuracy", st["td_bold"]), Paragraph("SAPO repeats the receipt total on every line of a multi-item order", st["td"]), Paragraph("Multi-item orders", st["td"]), Paragraph("Split net revenue proportionally per item so totals match (266.6M VND).", st["td"]),],
        [Paragraph("3. Consistency", st["td_bold"]), Paragraph("16 items split in two by SAPO's \"- Phien ban goc\" label; free-text staff notes", st["td"]), Paragraph("987 -> 971 SKUs", st["td"]), Paragraph("Merged duplicate names into 971 unique items, 8 categories & customer groups.", st["td"]),],
        [Paragraph("4. Completeness", st["td_bold"]), Paragraph("Quick-entry items at checkout without a barcode or cost", st["td"]), Paragraph("21 lines (0.5%)", st["td"]), Paragraph("99.5% matched real import costs (4,445 paid + 78 promo); 21 estimated via category median.", st["td"]),],
        [Paragraph("5. Uniqueness & GDPR", st["td_bold"]), Paragraph("3 exact duplicate lines, 4 export title rows, 3 customer PII columns", st["td"]), Paragraph("3 rows + 3 cols", st["td"]), Paragraph("Skipped title rows, removed duplicates, and deleted Name, Phone, Email.", st["td"]),],
        [Paragraph("6. Timeliness", st["td_bold"]), Paragraph("Final day Nov 21 ends at 16:44 (missing evening hours)", st["td"]), Paragraph("1 partial day", st["td"]), Paragraph("Flagged Nov 21 as incomplete so it never looks like an evening drop.", st["td"]),],
    ]
    audit_tbl = Table(audit_rows, colWidths=[34 * mm, 62 * mm, 24 * mm, 54 * mm])
    audit_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_SOFT]),
                ("BOX", (0, 0), (-1, -1), 0.5, RULE),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, RULE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(audit_tbl)

    # --- SECTION 4 ---
    story.append(Paragraph("4. Chart Choices (Course 2 Guidelines)", st["h1"]))
    story.append(
        Paragraph(
            "Following Course 2 guidelines, every chart starts its bar axis at zero, avoids 3D or pie charts, uses one vertical axis per panel, "
            "and states its main takeaway in the title. I used sorted horizontal bars for categories and Top-10 products (marking thin margins in red), "
            "a weekday-by-hour heatmap for opening hours (marking the Oct 9 launch outlier in red), and side-by-side bars for customer segments so total sales "
            "and average basket size do not distort each other (adding a Median 62k line to show skew against the 151k Mean).",
            st["body"],
        )
    )

    story.append(PageBreak())

    # --- SECTION 5: FINDINGS ---
    story.append(Paragraph("5. Findings & Practical Actions for My Store", st["h1"]))

    story.append(
        KeepTogether(
            [
                Paragraph("5.1 Q1 — Category Revenue vs. Gross Margin", st["h2"]),
                Image("figures/01_category_revenue_and_margin.png", width=165 * mm, height=84 * mm),
                Spacer(1, 2),
                Paragraph(
                    "• <b>Finding:</b> <i>Personal Care & Health</i> brings the most gross profit (+15.1M VND), while <i>Soft Drinks</i> (27.4%) and <i>Snacks</i> (26.4%) earn nearly double <i>Beer & Alcohol</i> (13.9%).<br/>"
                    "• <b>My Action:</b> At 13.9% gross margin—before paying rent and fridge electricity—I cannot afford to discount beer to match nearby shops. However, beer sits in dedicated cold fridges and moves fast (1,153 units), so I will keep fast-moving essentials stocked and test new items in higher-margin drinks and snacks.",
                    st["bullet"],
                ),
            ]
        )
    )
    story.append(Spacer(1, 4))

    story.append(
        KeepTogether(
            [
                Paragraph("5.2 Q2 — Hourly & Weekday Demand Timing", st["h2"]),
                Image("figures/02_hourly_weekday_heatmap.png", width=165 * mm, height=74 * mm),
                Spacer(1, 2),
                Paragraph(
                    "• <b>Finding:</b> The Fri 09–10h spike (22.9M total; 19.0M on Oct 9 alone, Orders #1003–#1033) was our grand opening. On normal days, <b>17:00–21:00 brings 45% of complete-day revenue</b>.<br/>"
                    "• <b>My Action:</b> Finish restocking shelves and fridges before 16:30 and keep full evening staff.",
                    st["bullet"],
                ),
            ]
        )
    )

    story.append(PageBreak())

    story.append(
        KeepTogether(
            [
                Paragraph("5.3 Q3 — Customer Segments & Basket Size (Observed Staff Notes)", st["h2"]),
                Image("figures/03_customer_segment_comparison.png", width=156 * mm, height=64 * mm),
                Spacer(1, 2),
                Paragraph(
                    "• <b>Finding:</b> Russian shoppers make up <b>70.5% of orders</b> (1,248 orders; 194.1M / 72.8% revenue) and spend <b>156k VND</b> per basket (26% more than local Vietnamese at 124k). Baskets are right-skewed (Mean 151k vs. Median 62k).<br/>"
                    "• <b>My Action:</b> Focus on Russian shoppers with Russian shelf labels and basic Russian phrases for my staff, while ignoring tiny groups under 20 orders (<i>Internal Staff n=17</i>, <i>Other Tourist n=16</i>).",
                    st["bullet"],
                ),
            ]
        )
    )
    story.append(Spacer(1, 3))

    story.append(
        KeepTogether(
            [
                Paragraph("5.4 Q4 — Top-10 Products (After Merging 16 Split SAPO Names)", st["h2"]),
                Image("figures/04_top10_products_profit_vs_margin.png", width=156 * mm, height=68 * mm),
                Spacer(1, 2),
                Paragraph(
                    "• <b>Finding:</b> Beers lead sales (<i>Heineken 330ml</i> = 7.22M, 12% margin), while <i>Calbee Granola 700g</i> (+1.17M, 30%) and <i>Youki Seasoning 520g</i> (+0.93M, 21%) deliver much stronger gross profit.<br/>"
                    "• <b>My Action:</b> Prevent stockouts on Top-10 sellers and place high-margin winners (<i>Calbee Granola</i>, <i>Youki</i>) at eye level.",
                    st["bullet"],
                ),
            ]
        )
    )

    # --- SECTION 6 ---
    story.append(Paragraph("6. Limitations & What I Need to Improve Next", st["h1"]))
    for lim in [
        "• <b>Short 44-Day Window:</b> Oct 9 – Nov 21 (with Nov 21 ending at 16:44) only covers six weeks and does not show tourist seasonality across the year.",
        "• <b>Holiday & Event Bias in the Heatmap:</b> As Prof. Osmani pointed out during my presentation, each weekday only appears <b>6 or 7 times</b> in 44 days, and the heatmap adds up total sales (SUM). Without tagging public holidays or special events, one busy holiday or opening weekend (e.g., Oct 9 = 41.0M, Oct 10 = 25.0M) can make a whole weekday look busy. Next, I will tag holidays/events and compare <b>median</b> hourly sales over more months.",
        "• <b>21.4% Unlabeled Orders:</b> 378 orders had no customer note from staff; among tagged orders, Russians represent 89.7%.",
        "• <b>Skewed Baskets & Small Groups:</b> Our average basket (151k) is pulled up by occasional bulk orders compared to the typical median basket (62k), and groups under 20 orders cannot be generalized.",
        "• <b>No Stock-Turnover Data Yet:</b> POS exports do not track stock on hand or how fast inventory turns over, which I need before cutting any low-margin product.",
        "• <b>Next Steps:</b> Add holiday tags, study which items customers buy together (market basket analysis), benchmark nearby Nha Trang competitors, and forecast weekly demand for our Top-20 products.",
    ]:
        story.append(Paragraph(lim, st["bullet"]))

    doc.build(story, onFirstPage=header_footer, onLaterPages=header_footer)
    shutil.copy(OUT_ROOT, OUT_REPORTS)
    shutil.copy(OUT_ROOT, Path("Submission") / OUT_ROOT.name)
    print("Generated plain store-owner PDF report:", OUT_ROOT, "-> copied to reports/ & Submission/")


if __name__ == "__main__":
    main()
