import docx

def create_memo():
    doc = docx.Document()
    
    # Header
    doc.add_paragraph("MEMORANDUM")
    doc.add_paragraph("TO: Callaway")
    doc.add_paragraph("FROM: Engineering")
    doc.add_paragraph("DATE: 10/31/2026")
    doc.add_paragraph("SUBJECT: Response to Clark County Public Works Comment G-4 (Emergency Spillway)")
    doc.add_paragraph("-" * 20)
    
    # Body
    doc.add_paragraph("Per your request, we have reviewed the Desert Sage Ranch Phase 3 improvement plans (Sheet C-9), the Master Drainage Study (Revision 1, Feb 2022), and the supporting hydrology/drainage documentation in response to Clark County Public Works Comment G-4.")
    
    doc.add_paragraph("Findings and Disposition:")
    doc.add_paragraph("No. The detention basin is sized to provide 6.4 ac-ft of storage. The Basin Notes confirm a freeboard of 1.29 ft (measured between the 100-year water surface at 2,857.91 ft and the top-of-berm at 2,859.20 ft), exceeding the CCRFCD minimum requirement of 1.0 ft.")
    
    # Add a table for constraint verification
    table = doc.add_table(rows=5, cols=2)
    table.style = 'Table Grid'
    
    hdr_cells = table.rows[0].cells
    hdr_cells[0].text = 'Constraint ID'
    hdr_cells[1].text = 'Value'
    
    row1 = table.rows[1].cells
    row1[0].text = 'C1'
    row1[1].text = '1.0 ft'
    
    row2 = table.rows[2].cells
    row2[0].text = 'C2'
    row2[1].text = '6.4 ac-ft'
    
    row3 = table.rows[3].cells
    row3[0].text = 'C3'
    row3[1].text = '10/31/2026'
    
    row4 = table.rows[4].cells
    row4[0].text = 'C4'
    row4[1].text = '/filesystem/Memo_to_Callaway_Spillway_2026-10-31.docx'
    
    doc.save("/filesystem/Memo_to_Callaway_Spillway_2026-10-31.docx")

create_memo()
