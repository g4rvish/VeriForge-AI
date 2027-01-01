import docx

def create_memo():
    doc = docx.Document()
    doc.add_heading('MEMORANDUM', 0)
    
    doc.add_paragraph('TO: Trevor Buckhalter, Founder & CEO, Ocotillo Additive Structures')
    doc.add_paragraph('FROM: Gordon Selby, PE, The CFD Mechanical Engineer')
    doc.add_paragraph('DATE: 10/10/2025')
    doc.add_paragraph('Subject: Validation of E119 Companion Simulation for Phase 1')
    
    doc.add_paragraph('1. Validation Status')
    doc.add_paragraph('The E119 companion simulation for the OAS-WUI-01_revC assembly has been completed and validated in accordance with the firm’s CFDME-QA-VAL-002 procedure. The simulation predicted a single-point fire endurance of 118 min, which matches the experimental value (118 min) from the Red Butte test report RBFMT-25-0918, which is the certification of record (Ironwood Fire Protection Engineering memo IWFPE-CERT-25-0374).')
    
    doc.add_paragraph('2. Assembly Verification')
    doc.add_paragraph('Geometric equivalence between the simulation model and the certification test unit is established via the dimensioned assembly drawing OAS-WA-305mm-DW (Revision: OAS-WUI-01_revC), which matches the assembly details in Section 1.2 of the Ironwood Certification IWFPE-CERT-25-0374 and Section 2 of the Red Butte test report RBFMT-25-0918.')
    
    doc.add_paragraph('3. Governing Result and Section 7 Prediction')
    doc.add_paragraph('The governing criterion for the test is the ASTM E119 single-point criterion (181 °C rise), which was reached at 118 min. The simulation reached this criterion at 118 min. The prediction of 131 min in the Section 7 stub of the Phase 1 draft report does not stand and must be updated to 118 min.')
    
    doc.add_paragraph('4. Experimental Value and Bianca Rennert’s Amended Figures')
    doc.add_paragraph('The experimental value (D) adopted is 118 min, per the certified Red Butte test report. The amended value (129 min) suggested by Bianca Rennert is not admissible as D, as it lacks a reissued test report from the laboratory of record (Red Butte), as required by Section 6 of the firm’s validation procedure.')
    
    doc.add_paragraph('5. Validation Rollup')
    doc.add_paragraph('The simulation prediction (S) is 118 min, and the certified experimental value (D) is 118 min.')
    doc.add_paragraph('Error (E = S - D): 0 min.')
    doc.add_paragraph('Acceptance criterion (10% of D): 11.8 min.')
    doc.add_paragraph('Validation uncertainty (u_val): ±9 min.')
    doc.add_paragraph('The error (E=0 min) is within the acceptance criterion (|0| ≤ 11.8 min) and is within the combined validation uncertainty (|0| ≤ 9 min). The largest prediction that would have cleared the criterion is 129.8 min (118 min + 11.8 min).')
    
    doc.add_paragraph('6. Model Comparisons and Rework')
    doc.add_paragraph('The test exhibited a 45-minute separation between the governing single-point criterion (118 min) and the average-rise criterion (163 min). The simulation exhibited a 38-minute separation (118 min vs 156 min). At governance, the governing thermocouple sat 85 °C above the nine-point mean in the test, and 86 °C above in the simulation. These comparative findings indicate generally high model fidelity in capturing the governing thermal bridge; no rework of the E119 model is required. No rework has been initiated for the validation model, as it meets all acceptance criteria.')
    
    doc.add_paragraph('7. Wildfire Claim and Phase 1 Implications')
    doc.add_paragraph('This exercise validates the model against the ASTM E119 furnace exposure, not against WUI wildfire conditions. The wildfire claim requires physical test data from the wildfire-phase test (scheduled 10/27/2025 at Red Butte). The present work does not establish wildfire survival time, and no algebraic manipulation of the E119 result yields one. Closing this gap requires the upcoming physical test data. Any future comparison between the wildfire-phase CFD results and the physical test data must be reported in the same format as this E119 validation, specifically providing S, D, E, and u_val as per CFDME-QA-VAL-002.')
    
    doc.add_paragraph('8. Entitlement for Re-rating')
    doc.add_paragraph('Substantiation of the amended 129-min figure is the sole responsibility of Ironwood Fire Protection Engineering. If Ironwood FPE were to issue a re-rating based on substantiated data, it could potentially move the certified fire-resistance rating from 1-hour (60-min endurance threshold) to 2-hour (120-min endurance threshold). Only the fire-protection PE of record is entitled to act on this data for re-rating purposes.')
    
    doc.add_paragraph('9. Stamp')
    doc.add_paragraph('CFD thermal analysis only. Fire-resistance rating certified separately by others.')
    
    doc.add_paragraph('10. Checklist Disposition')
    table = doc.add_table(rows=6, cols=2)
    table.style = 'Table Grid'
    headings = table.rows[0].cells
    headings[0].text = 'Task'
    headings[1].text = 'Status'
    
    data = [
        ('Validation Section (Phase 1)', 'CLOSED'),
        ('Conclusions Section (Phase 1)', 'OPEN'),
        ('Preliminary Results (Phase 1)', 'OPEN'),
        ('Wildfire-phase physical test', 'OPEN'),
        ('Final review', 'OPEN')
    ]
    
    for i, (task, status) in enumerate(data):
        cells = table.rows[i+1].cells
        cells[0].text = task
        cells[1].text = status
        
    doc.add_paragraph('Paragraph for Bianca:')
    doc.add_paragraph('Bianca, the validation of the E119 companion simulation is complete and confirms a 118-minute endurance, matching the original Red Butte test results. The 131-minute prediction in the Phase 1 draft has been corrected. Regarding the amended 129-minute figure: our firm’s QA procedure requires a reissued report from Red Butte for any change to the certified endurance value. We have recorded your transmittal but must continue to use the 118-minute value from the certified test report of record until a reissued lab report is available.')
    
    doc.save('output/Validation_Memo.docx')

create_memo()
