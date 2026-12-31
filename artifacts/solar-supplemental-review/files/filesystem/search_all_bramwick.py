import os
import fitz
import docx
import pandas as pd

def search_pdf(path):
    doc = fitz.open(path)
    for i, page in enumerate(doc):
        text = page.get_text()
        if 'bramwick' in text.lower():
            print(f"Found in PDF {path} page {i+1}")

def search_docx(path):
    doc = docx.Document(path)
    for p in doc.paragraphs:
        if 'bramwick' in p.text.lower():
            print(f"Found in DOCX {path}: {p.text}")
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if 'bramwick' in cell.text.lower():
                    print(f"Found in DOCX Table {path}: {cell.text}")

def search_xlsx(path):
    xl = pd.ExcelFile(path)
    for sheet in xl.sheet_names:
        df = xl.parse(sheet)
        for col in df.columns:
            m = df[df[col].astype(str).str.contains('bramwick', case=False, na=False)]
            if not m.empty:
                print(f"Found in XLSX {path} -> {sheet} -> col {col}")

for root, dirs, files in os.walk('/filesystem'):
    for file in files:
        fpath = os.path.join(root, file)
        try:
            if file.endswith('.pdf'):
                search_pdf(fpath)
            elif file.endswith('.docx'):
                search_docx(fpath)
            elif file.endswith('.xlsx'):
                search_xlsx(fpath)
            elif file.endswith(('.txt', '.eml', '.log')):
                with open(fpath, 'r', errors='ignore') as f:
                    content = f.read()
                    if 'bramwick' in content.lower():
                        print(f"Found in text/eml {fpath}")
        except Exception as e:
            pass
