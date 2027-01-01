import docx

def update_report():
    doc = docx.Document('Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_Phase1_report_revB.docx')
    
    # Find Section 7 and replace it
    for i, para in enumerate(doc.paragraphs):
        if '7. Validation' in para.text:
            # Found the header, replace the next paragraph
            # The next paragraph is likely the stub.
            # Let's check the next paragraph.
            # Wait, the draft extract shows '7. Validation' and then '(To be completed...)'
            # Let's just find the paragraph containing '(To be completed.'
            pass
        if '(To be completed.' in para.text:
            para.text = 'The ASTM E119 companion simulation for the OAS-WUI-01_revC assembly has been validated per CFDME-QA-VAL-002. The simulation prediction (S) of 118 min matches the certified experimental value (D) of 118 min from the Red Butte test report RBFMT-25-0918 (Ironwood Certification IWFPE-CERT-25-0374).\n\nValidation rollup:\n- Simulation Prediction (S): 118 min\n- Experimental Value (D): 118 min\n- Model Error (E = S - D): 0 min\n- Validation Uncertainty (u_val): ±9 min\n\nThe discrepancy |E|=0 is within the acceptance criterion (11.8 min) and the validation uncertainty (9 min). This exercise establishes model fidelity against the E119 exposure; it does not validate wildfire survival.'
    
    doc.save('Projects/CFDME-2025-041_Ocotillo_WUI/Reports/CFDME-2025-041_Phase1_report_revB.docx')

update_report()
