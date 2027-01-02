from docx import Document

doc = Document()
doc.add_heading('DER Program Office Response', 0)
doc.add_paragraph('Date: 07/14/2025')
doc.add_paragraph('To: Northline Renewables')
doc.add_paragraph('Subject: Response to Pre-Application Request for Feeder ALN-108')

doc.add_paragraph('Dear Northline Renewables,')
doc.add_paragraph('We are in receipt of your pre-application request dated 07/02/2025 for 3 MW of pure-generation capacity on Feeder ALN-108.')
doc.add_paragraph('Following a review of the Alleniom Utilities active interconnection queue as of 07/14/2025, we must inform you that Feeder ALN-108 does not have the capacity to accommodate your request.')
doc.add_paragraph('The published capacity of Feeder ALN-108 is 3.0 MW. Our records indicate that the feeder is already fully committed, with a total of 3.99 MW of capacity allocated to the following projects:')
doc.add_paragraph('- PXA-2023-0894: 1.1 MW')
doc.add_paragraph('- PXA-2024-0091: 0.69 MW')
doc.add_paragraph('- PXA-2024-0231: 1.2 MW')
doc.add_paragraph('- PXA-2025-0044: 1.0 MW')

doc.add_paragraph('Consequently, your request for 3 MW of capacity is denied at this time.')
doc.add_paragraph('Sincerely,')
doc.add_paragraph('DER Program Office')
doc.add_paragraph('Alleniom Utilities')

doc.save('/filesystem/ALN-108_PreApplication_Response.docx')
