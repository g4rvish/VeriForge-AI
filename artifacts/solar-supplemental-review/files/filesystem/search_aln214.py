import pandas as pd
import os
import fitz
import docx

def search_all_files():
    print("Searching for ALN-214 across files...")
    for root, dirs, files in os.walk('/filesystem'):
        for file in files:
            fpath = os.path.join(root, file)
            try:
                if file.endswith('.xlsx'):
                    xl = pd.ExcelFile(fpath)
                    for sheet in xl.sheet_names:
                        df = xl.parse(sheet)
                        for col in df.columns:
                            m = df[df[col].astype(str).str.contains('ALN-214', case=False, na=False)]
                            if not m.empty:
                                print(f"XLSX match: {fpath} -> {sheet} -> col {col}")
                                print(m)
                elif file.endswith('.docx'):
                    doc = docx.Document(fpath)
                    for p in doc.paragraphs:
                        if 'aln-214' in p.text.lower():
                            print(f"DOCX paragraph match: {fpath}: {p.text}")
                    for table in doc.tables:
                        for row in table.rows:
                            for cell in row.cells:
                                if 'aln-214' in cell.text.lower():
                                    print(f"DOCX table match: {fpath}: {cell.text}")
                elif file.endswith('.pdf'):
                    doc = fitz.open(fpath)
                    for i, page in enumerate(doc):
                        text = page.get_text()
                        if 'aln-214' in text.lower():
                            print(f"PDF match: {fpath} page {i+1}")
            except Exception as e:
                pass

search_all_files()
