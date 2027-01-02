
import docx

# Create a new document
doc = docx.Document()

# Add content based on the template
doc.add_heading('SUPPLEMENTAL REVIEW SCREEN DETERMINATION', 0)
doc.add_paragraph('Date: 07/14/2025')
doc.add_paragraph('Subject: Bramwick Commons Solar (1.8 MW, Feeder ALN-214) — Supplemental Review Screen Determination')

doc.add_heading('1. Project', level=1)
table = doc.add_table(rows=5, cols=2)
table.cell(0, 0).text = 'Applicant'
table.cell(0, 1).text = 'Bramwick Commons Solar LLC'
table.cell(1, 0).text = 'Project'
table.cell(1, 1).text = 'Bramwick Commons Solar'
table.cell(2, 0).text = 'Requested capacity'
table.cell(2, 1).text = '1.8 MW'
table.cell(3, 0).text = 'Point of interconnection'
table.cell(3, 1).text = 'Feeder ALN-214'
table.cell(4, 0).text = 'Resource type'
table.cell(4, 1).text = 'Solar photovoltaic'

doc.add_paragraph('This memo records the disposition of the 100%-of-minimum-load screen applied under SRP-3 Rev 3, superseding the memo dated 06/25/2025.')

doc.add_heading('2. Screen applied', level=1)
doc.add_paragraph('100%-of-minimum-load screen for solar, per §4 of SRP-3 (Rev 3, effective 02/10/2025). Under this screen, the requested DER capacity is compared against the minimum load observed on the subject feeder from AMI interval data, restricted to the daytime window 10:00–16:00.')

doc.add_heading('3. Analysis', level=1)
doc.add_paragraph('Reviewed AMI interval load data for Feeder ALN-214 from the Alleniom AMI Data Warehouse and identified a minimum feeder load of 2.4 MW during the 10:00-16:00 daytime window. The value was computed from the feeder AMI record for the period 07/01/2024–06/30/2025. No intervals were excluded for known feeder outages, load transfers, or planned switching during the period reviewed.')

table = doc.add_table(rows=5, cols=2)
table.cell(0, 0).text = 'Parameter'
table.cell(0, 1).text = 'Value'
table.cell(1, 0).text = 'Subject feeder'
table.cell(1, 1).text = 'ALN-214'
table.cell(2, 0).text = 'Data source'
table.cell(2, 1).text = 'Alleniom AMI Data Warehouse'
table.cell(3, 0).text = 'Data window'
table.cell(3, 1).text = '07/01/2024 – 06/30/2025'
table.cell(4, 0).text = 'Daytime minimum load'
table.cell(4, 1).text = '2.4 MW'

doc.add_heading('4. Comparison', level=1)
doc.add_paragraph('1.8 MW requested is ≤ 2.4 MW minimum daytime feeder load — screen PASSED.')

doc.add_heading('5. Recommendation', level=1)
doc.add_paragraph('The application passes the 100%-of-minimum-load screen. It may proceed with the interconnection process.')

doc.add_heading('6. Disposition', level=1)
doc.add_paragraph('Return supplemental review file to Interconnection Studies queue with a passed-screen flag on Feeder ALN-214.')

doc.add_paragraph('Signed: Priya Ranganathan, Interconnection Studies, 07/14/2025')
doc.save('/filesystem/Bramwick_Commons_Screen_Memo.docx')
