import docx

doc = docx.Document("/filesystem/Studies/Bramwick_Commons_Screening_Memo_v1.docx")
print("=== PARAGRAPHS ===")
for p in doc.paragraphs:
    print(p.text)

print("\n=== TABLES ===")
for table in doc.tables:
    for row in table.rows:
        print([cell.text.strip() for cell in row.cells])
