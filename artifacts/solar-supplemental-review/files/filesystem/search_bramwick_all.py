import os
import openpyxl
import pandas as pd
import docx
import fitz

def search_bramwick():
    print("Searching for 'Bramwick' across files...")
    for root, dirs, files in os.walk('/filesystem'):
        for file in files:
            fpath = os.path.join(root, file)
            try:
                if file.endswith('.xlsx'):
                    xl = pd.ExcelFile(fpath)
                    for sheet in xl.sheet_names:
                        df = xl.parse(sheet)
                        for col in df.columns:
                            m = df[df[col].astype(str).str.contains('Bramwick', case=False, na=False)]
                            if not m.empty:
                                print(f"XLSX match: {fpath} -> {sheet} -> col {col}")
                                print(m)
                elif file.endswith('.docx'):
                    doc = docx.Document(fpath)
                    for i, p in enumerate(doc.paragraphs):
                        if 'bramwick' in p.text.lower():
                            print(f"DOCX paragraph match: {fpath} (p {i}): {p.text}")
                    for table in doc.tables:
                        for row in table.rows:
                            for cell in row.cells:
                                if 'bramwick' in cell.text.lower():
                                    print(f"DOCX table match: {fpath}: {cell.text}")
                elif file.endswith('.pdf'):
                    doc = fitz.open(fpath)
                    for i, page in enumerate(doc):
                        text = page.get_text()
                        if 'bramwick' in text.lower():
                            print(f"PDF match: {fpath} page {i+1}")
            except Exception as e:
                pass

search_bramwick()
