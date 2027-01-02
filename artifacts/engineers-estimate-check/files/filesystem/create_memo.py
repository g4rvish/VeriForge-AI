from docx import Document

doc = Document()
doc.add_heading('Memorandum', 0)
doc.add_paragraph('To: Callaway')
doc.add_paragraph('From: [Your Name]')
doc.add_paragraph('Date: 10/31/2026')
doc.add_paragraph('Subject: Audit of Section 2 — Storm Drain and Detention, DSR Phase 3 Engineer\'s Estimate')

doc.add_paragraph('Following your request, I have audited "Section 2 — Storm Drain and Detention" in the Phase 3 Engineer\'s Estimate (`DSR_Ph3_Engineers_Estimate.xlsx`) against the improvement plans (`DSR_Ph3_Improvement_Plans_C1-C9.pdf`) and the HGL report (`DSR_Ph3_StormDrain_HGL.xlsx`).')

doc.add_paragraph('The following discrepancies were identified and reconciled:')

table = doc.add_table(rows=1, cols=6)
table.style = 'Table Grid'
hdr_cells = table.rows[0].cells
hdr_cells[0].text = 'Item'
hdr_cells[1].text = 'Description'
hdr_cells[2].text = 'Discrepancy/Flag'
hdr_cells[3].text = 'Original Qty'
hdr_cells[4].text = 'Corrected Qty'
hdr_cells[5].text = 'Action'

data = [
    ('2.30', 'Catch basin', 'Type A specified; Plan shows Type G', '12', '15', 'Flagged'),
    ('2.35', 'Storm drain manhole', 'Discrepancy in structure count', '14', '7', 'Flagged')
]

for item, desc, flag, orig, corr, action in data:
    row_cells = table.add_row().cells
    row_cells[0].text = item
    row_cells[1].text = desc
    row_cells[2].text = flag
    row_cells[3].text = orig
    row_cells[4].text = corr
    row_cells[5].text = action

doc.add_paragraph('\nAs per the instruction to leave the amount already carried in the subtotal for flagged items, the Section 2 subtotal remains $1,276,934.')
doc.add_paragraph('The revised total bond figure for Phase 3 remains $5,357,000.')

doc.save('/filesystem/Correspondence/Client/Memo_to_Callaway_2026-10-31.docx')
