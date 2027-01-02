import docx

doc = docx.Document("/filesystem/Memo_to_Callaway_Spillway_2026-10-31.docx")
for p in doc.paragraphs:
    print(f"PARA: '{p.text}'")
