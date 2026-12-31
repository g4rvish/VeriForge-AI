import fitz
import pandas as pd
import openpyxl
import os

def dump_pdf(path):
    print(f"\n================ PDF: {path} ================")
    doc = fitz.open(path)
    for page_num in range(len(doc)):
        print(f"--- Page {page_num+1} ---")
        print(doc[page_num].get_text())

def dump_docx(path):
    import docx
    print(f"\n================ DOCX: {path} ================")
    doc = docx.Document(path)
    for p in doc.paragraphs:
        if p.text.strip():
            print(p.text)
    for table in doc.tables:
        print("--- Table ---")
        for row in table.rows:
            print([cell.text.strip() for cell in row.cells])

def analyze_ami(path):
    print(f"\n================ AMI Analysis: {path} ================")
    df = pd.read_excel(path, sheet_name=0, header=2) # header is on row 2 (0-indexed or check rows)
    print("Columns:", df.columns)
    print(df.head())
    print(df.tail())
    # Let's inspect rows 0 to 5 to see actual data structure
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    print("Row 1:", [cell.value for cell in ws[1]])
    print("Row 2:", [cell.value for cell in ws[2]])
    print("Row 3:", [cell.value for cell in ws[3]])

# Let's run analyses
dump_pdf("/filesystem/Standards/SRP-3_Rev3_Supplemental_Review_Procedure.pdf")
dump_docx("/filesystem/Correspondence/2025-07-01_RegAffairs_Tasking_Memo.docx")
dump_docx("/filesystem/Correspondence/2025-06-27_Backlog_Review_Directive.docx")
analyze_ami("/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx")
