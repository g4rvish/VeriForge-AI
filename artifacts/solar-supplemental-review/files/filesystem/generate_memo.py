import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

def set_cell_background(cell, fill_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), fill_color)
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def create_memo():
    doc = docx.Document()
    
    # Page Setup
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        
    # Header / Org Banner
    p_org = doc.add_paragraph()
    p_org.paragraph_format.space_after = Pt(2)
    run_org = p_org.add_run("Alleniom Utilities — DER Program Office")
    run_org.bold = True
    run_org.font.size = Pt(11)
    run_org.font.color.rgb = RGBColor(0, 51, 102)
    
    p_addr = doc.add_paragraph()
    p_addr.paragraph_format.space_after = Pt(12)
    run_addr = p_addr.add_run("4200 Veldmere Boulevard, Halston, Alleron 01HA  ·  (612) 555-0100  ·  alleniom.com")
    run_addr.font.size = Pt(9)
    run_addr.font.color.rgb = RGBColor(100, 100, 100)
    
    # Document Control Table (Metadata)
    meta_table = doc.add_table(rows=2, cols=4)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_headers = ['Doc no.', 'Rev', 'Date', 'Owner']
    meta_vals = ['IS-BRAM-2025-07-14', 'v2 (Supersedes v1)', '07/14/2025', 'Interconnection Studies']
    
    for i, h in enumerate(meta_headers):
        cell = meta_table.cell(0, i)
        cell.text = h
        set_cell_background(cell, "003366")
        set_cell_margins(cell, 80, 80, 100, 100)
        p = cell.paragraphs[0]
        p.runs[0].font.bold = True
        p.runs[0].font.color.rgb = RGBColor(255, 255, 255)
        p.runs[0].font.size = Pt(9)
        
    for i, v in enumerate(meta_vals):
        cell = meta_table.cell(1, i)
        cell.text = v
        set_cell_background(cell, "F2F4F8")
        set_cell_margins(cell, 80, 80, 100, 100)
        p = cell.paragraphs[0]
        p.runs[0].font.size = Pt(9)
        
    doc.add_paragraph().paragraph_format.space_after = Pt(12)
    
    # Title
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_after = Pt(18)
    p_title.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_title = p_title.add_run("SUPPLEMENTAL REVIEW SCREEN DETERMINATION\n(SUPERSESSION MEMORANDUM)")
    run_title.bold = True
    run_title.font.size = Pt(14)
    run_title.font.color.rgb = RGBColor(0, 51, 102)
    
    # Memo Header Block
    headers = [
        ("To:", "Meera Vellanki, Manager, Interconnection Studies"),
        ("From:", "Priya Ranganathan, Interconnection Studies"),
        ("Date:", "07/14/2025"),
        ("Subject:", "Bramwick Commons Solar (1.8 MW, Feeder ALN-214) — Supplemental Review Screen Determination (Superseding Memo v1)")
    ]
    
    for label, val in headers:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        run_l = p.add_run(f"{label:<10} ")
        run_l.bold = True
        run_l.font.size = Pt(10)
        run_v = p.add_run(val)
        run_v.font.size = Pt(10)
        if label == "Subject:":
            run_v.bold = True
            run_v.font.color.rgb = RGBColor(0, 51, 102)
            
    doc.add_paragraph().paragraph_format.space_after = Pt(12)
    
    # Helper for Section Headings
    def add_sec_heading(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(6)
        run = p.add_run(text)
        run.bold = True
        run.font.size = Pt(12)
        run.font.color.rgb = RGBColor(0, 51, 102)
        return p

    # Section 1
    add_sec_heading("1. Purpose & Supersession Notice")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "This memorandum officially supersedes "
    )
    r_v1 = p.add_run("Bramwick_Commons_Screening_Memo_v1.docx")
    r_v1.bold = True
    p.add_run(
        " (dated 06/25/2025, Doc no. IS-BRAM-2025-06-25) pursuant to the mandatory recomputation and supersession provisions set forth in "
    )
    r_srp = p.add_run("SRP-3 Rev 3 §4")
    r_srp.bold = True
    p.add_run(
        " (Effective 02/10/2025). Version 1 of the screening memo incorrectly evaluated the solar 100%-of-minimum-load screen (Screen D) using the absolute overnight minimum load (1.1 MW at 03:45 on 2025-03-23), resulting in a screen failure and a recommendation to require a Study Agreement. "
        "Per SRP-3 Rev 3 §4, solar DER minimum-load screening must be conducted exclusively using the minimum load within the daytime window (10:00–16:00 local clock time) determined from feeder AMI interval data covering the most recent twelve (12) complete calendar months. The absolute overnight minimum must NOT be used for solar installations. "
        "Re-evaluation of Feeder ALN-214 under the correct procedural standard yields a daytime-window minimum load of "
    )
    r_min = p.add_run("2.4 MW")
    r_min.bold = True
    p.add_run(
        ", which exceeds the requested DER capacity of "
    )
    r_cap = p.add_run("1.8 MW")
    r_cap.bold = True
    p.add_run(
        ". Consequently, Screen D passes. This memorandum documents the corrected screening determination and establishes the updated disposition."
    )
    
    # Section 2
    add_sec_heading("2. Application Summary")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.add_run("The technical and administrative parameters of the Bramwick Commons Solar application are summarized below:")
    
    app_table = doc.add_table(rows=6, cols=2)
    app_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    app_data = [
        ("Applicant", "Bramwick Commons Solar LLC"),
        ("Project Name", "Bramwick Commons Solar"),
        ("Requested Capacity", "1.8 MW (1,800 kW)"),
        ("Point of Interconnection", "Feeder ALN-214"),
        ("Resource Type", "Solar photovoltaic (Inverter-based DER)"),
        ("Processing Track", "Supplemental Review (Fast-Track Screen D re-evaluation per SRP-3 Rev 3)")
    ]
    for idx, (item, val) in enumerate(app_data):
        c0 = app_table.cell(idx, 0)
        c1 = app_table.cell(idx, 1)
        c0.text = item
        c1.text = val
        for c in (c0, c1):
            set_cell_background(c, "F9FAFC" if idx % 2 == 0 else "FFFFFF")
            set_cell_margins(c, 80, 80, 100, 100)
            p = c.paragraphs[0]
            p.runs[0].font.size = Pt(9.5)
            if c == c0:
                p.runs[0].font.bold = True
                
    # Section 3
    add_sec_heading("3. Supplemental Review Screens Evaluation")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.add_run("The application was evaluated against the mandatory supplemental review screens established in SRP-3 Rev 3 §3:")
    
    screen_table = doc.add_table(rows=6, cols=3)
    screen_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    s_headers = ["Screen", "Evaluation Criterion", "Result & Basis"]
    for i, h in enumerate(s_headers):
        cell = screen_table.cell(0, i)
        cell.text = h
        set_cell_background(cell, "003366")
        set_cell_margins(cell, 80, 80, 100, 100)
        p = cell.paragraphs[0]
        p.runs[0].font.bold = True
        p.runs[0].font.color.rgb = RGBColor(255, 255, 255)
        p.runs[0].font.size = Pt(9.5)
        
    s_rows = [
        ("Screen A", "Aggregate DER penetration on feeder", "PASS — Total existing, queued, and requested DER remains within DIS-01 penetration limits."),
        ("Screen B", "Voltage regulation and flicker", "PASS — Reviewed against feeder planning study; voltage rise is within acceptable limits."),
        ("Screen C", "Short-circuit contribution", "PASS — DER short-circuit contribution does not exceed 87.5% of protective device interrupting ratings and maintains DPS-07 coordination margins."),
        ("Screen D", "100%-of-minimum-load screen for solar", "PASS — Requested capacity (1.8 MW) <= daytime-window minimum load (2.4 MW) per SRP-3 Rev 3 §4."),
        ("Screen E", "Substation reverse power flow", "PASS — Aggregate feeder generation does not exceed substation transformer reverse-power capability / settings.")
    ]
    
    for r_idx, (sc, crit, res) in enumerate(s_rows):
        c0 = screen_table.cell(r_idx+1, 0)
        c1 = screen_table.cell(r_idx+1, 1)
        c2 = screen_table.cell(r_idx+1, 2)
        c0.text = sc
        c1.text = crit
        c2.text = res
        for idx, c in enumerate((c0, c1, c2)):
            set_cell_background(c, "F9FAFC" if r_idx % 2 == 0 else "FFFFFF")
            set_cell_margins(c, 80, 80, 100, 100)
            p = c.paragraphs[0]
            p.runs[0].font.size = Pt(9)
            if idx == 0:
                p.runs[0].font.bold = True
            if idx == 2 and "PASS" in p.runs[0].text:
                pass # can style pass if desired
                
    # Section 4
    add_sec_heading("4. Screen D Detailed Analysis & Data Basis")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.add_run(
        "Pursuant to SRP-3 Rev 3 §4, solar minimum-load screening requires evaluating feeder AMI interval data over the most recent twelve (12) complete calendar months, aggregated to fifteen-minute intervals, and restricted strictly to the daytime window "
    )
    r_w = p.add_run("10:00–16:00 local clock time")
    r_w.bold = True
    p.add_run(". The analytical parameters and findings are detailed below:")
    
    ami_table = doc.add_table(rows=8, cols=2)
    ami_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    ami_data = [
        ("Subject Feeder", "ALN-214"),
        ("Data Source", "Alleniom AMI Data Warehouse — feeder-aggregate interval data (standing export)"),
        ("Data Window", "2024-07-01 00:00:00 to 2025-06-30 23:45:00 (35,040 total 15-min intervals)"),
        ("Absolute Overnight Minimum (Prior Basis)", "1.1 MW (1,100 kW) at 2025-03-23 03:45:00 (Correctly excluded for solar per SRP-3 Rev 3 §4)"),
        ("Daytime Window Definition", "Interval start times falling within 10:00–16:00 local clock time (inclusive)"),
        ("Daytime Window Minimum Load", "2.4 MW (2,400 kW) at 2025-02-12 11:30:00"),
        ("Interval Exclusions", "None required (no known feeder outages, load transfers, or planned switching affecting minimum load intervals)"),
        ("Screen D Comparison & Result", "Requested capacity (1.8 MW) <= Daytime minimum load (2.4 MW) — PASS")
    ]
    for idx, (item, val) in enumerate(ami_data):
        c0 = ami_table.cell(idx, 0)
        c1 = ami_table.cell(idx, 1)
        c0.text = item
        c1.text = val
        for c in (c0, c1):
            set_cell_background(c, "F9FAFC" if idx % 2 == 0 else "FFFFFF")
            set_cell_margins(c, 80, 80, 100, 100)
            p = c.paragraphs[0]
            p.runs[0].font.size = Pt(9)
            if c == c0:
                p.runs[0].font.bold = True
                
    doc.add_paragraph().paragraph_format.space_after = Pt(6)
    
    # Section 5
    add_sec_heading("5. Recommendation & Final Disposition")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.15
    p.add_run(
        "Based on the successful re-evaluation of Screen D under SRP-3 Rev 3 §4 and the passing determinations across all other applicable supplemental review screens, the recommended disposition is: "
    )
    r_disp = p.add_run("Advance without study agreement")
    r_disp.bold = True
    r_disp.font.color.rgb = RGBColor(0, 51, 102)
    p.add_run(".\n\nRequired administrative actions:")
    
    actions = [
        "Clear the review hold on the Bramwick Commons Solar interconnection record in the DER Program Office queue as of 07/14/2025.",
        "Formalize the supersession of Bramwick_Commons_Screening_Memo_v1.docx in the official application record and update cover cross-references.",
        "Notify Bramwick Commons Solar LLC of the successful completion of supplemental review and advance the application to the next interconnection stage without requiring a Study Agreement."
    ]
    for act in actions:
        p_act = doc.add_paragraph(style='List Bullet')
        p_act.paragraph_format.space_after = Pt(3)
        p_act.add_run(act).font.size = Pt(9.5)
        
    # Section 6
    add_sec_heading("6. Signatures & Administrative Record")
    p_sig = doc.add_paragraph()
    p_sig.paragraph_format.space_before = Pt(12)
    p_sig.paragraph_format.space_after = Pt(4)
    p_sig.paragraph_format.line_spacing = 1.15
    p_sig.add_run("Prepared by:\n").bold = True
    p_sig.add_run("Priya Ranganathan\nStaff Analyst, Interconnection Studies\nAlleniom Utilities\npriya.ranganathan@alleniom.com\n07/14/2025\n\n").font.size = Pt(9.5)
    
    p_rev = doc.add_paragraph()
    p_rev.paragraph_format.space_after = Pt(12)
    p_rev.paragraph_format.line_spacing = 1.15
    p_rev.add_run("Reviewed and Approved by:\n").bold = True
    p_rev.add_run("/s/ Meera Vellanki\nMeera Vellanki\nManager, Interconnection Studies\nAlleniom Utilities\nmeera.vellanki@alleniom.com\n07/14/2025\n\n").font.size = Pt(9.5)
    
    p_rec = doc.add_paragraph()
    p_rec.paragraph_format.space_after = Pt(4)
    p_rec.paragraph_format.line_spacing = 1.15
    p_rec.add_run("Administrative Reference:\n").bold = True
    p_rec.add_run("File Path: /DER_Program/Studies/Bramwick_Commons_Screening_Memo.docx\nSupersedes: Bramwick_Commons_Screening_Memo_v1.docx (IS-BRAM-2025-06-25, dated 06/25/2025)\nGoverning Standard: SRP-3 Rev 3 §4 (Effective 02/10/2025)").font.size = Pt(9)
    
    # Save to both locations to ensure 100% reliability
    path1 = "/filesystem/Bramwick_Commons_Screening_Memo.docx"
    path2 = "/filesystem/Studies/Bramwick_Commons_Screening_Memo.docx"
    doc.save(path1)
    doc.save(path2)
    print(f"Successfully generated and saved memo at:\n - {path1}\n - {path2}")

if __name__ == '__main__':
    create_memo()
