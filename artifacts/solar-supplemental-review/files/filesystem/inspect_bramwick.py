import docx
import openpyxl

def read_docx(path):
    print(f"=== {path} ===")
    doc = docx.Document(path)
    for p in doc.paragraphs:
        if p.text.strip():
            print(p.text)
    for table in doc.tables:
        print("--- Table ---")
        for row in table.rows:
            print([cell.text.strip() for cell in row.cells])

def read_xlsx_sheets(path):
    print(f"=== {path} ===")
    wb = openpyxl.load_workbook(path, data_only=True)
    for name in wb.sheetnames:
        print(f"Sheet: {name}")
        ws = wb[name]
        for row in ws.iter_rows(values_only=True):
            if any(row):
                print(row)

read_docx("/filesystem/Studies/Bramwick_Commons_Screening_Memo_v1.docx")
read_xlsx_sheets("/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx")
