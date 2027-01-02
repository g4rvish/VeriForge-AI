
import docx

# Load the template
doc = docx.Document('/filesystem/Studies/Bramwick_Commons_Screening_Memo_v1.docx')

# Update all paragraphs
def update_text(text):
    text = text.replace('06/25/2025', '07/14/2025')
    text = text.replace('1.1 MW', '2.4 MW')
    text = text.replace('FAILED', 'PASSED')
    text = text.replace('exceeds', 'is <=')
    text = text.replace('a failed-screen flag', 'a passed-screen flag')
    text = text.replace('Study Agreement required prior to advancement. The application should not proceed on the supplemental-review track. A Study Agreement should be offered to Bramwick Commons Solar LLC, with the scope covering the technical conditions that gave rise to the failed screen on Feeder ALN-214.', 'The application passes the 100%-of-minimum-load screen. It may proceed with the interconnection process.')
    return text

for p in doc.paragraphs:
    p.text = update_text(p.text)

# Update specific tables
# Table 0: Doc no.
doc.tables[0].cell(1, 0).text = 'IS-BRAM-2025-07-14'
doc.tables[0].cell(1, 2).text = '07/14/2025'

# Table 2: Analysis
doc.tables[2].cell(3, 1).text = '07/01/2024 – 06/30/2025'
doc.tables[2].cell(4, 1).text = 'Fifteen (15) minutes'
doc.tables[2].cell(5, 1).text = '2.4 MW'

# Table 3: Comparison
doc.tables[3].cell(1, 1).text = '2.4 MW'
doc.tables[3].cell(1, 2).text = 'PASSED'

# Save as new document
doc.save('/filesystem/Bramwick_Commons_Screen_Memo.docx')

# Also edit the old one
doc_old = docx.Document('/filesystem/Studies/Bramwick_Commons_Screening_Memo_v1.docx')
doc_old.add_paragraph('SUPERSEDED by Bramwick_Commons_Screen_Memo.docx on 07/14/2025')
doc_old.save('/filesystem/Studies/Bramwick_Commons_Screening_Memo_v1.docx')
