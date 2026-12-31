import docx

doc = docx.Document("/filesystem/Studies/Bramwick_Commons_Screening_Memo_v1.docx")
print("=== PARAGRAPHS ===")
for i, p in enumerate(doc.paragraphs):
    print(f"[{i}] {p.text}")

print("\n=== TABLES ===")
for t_idx, table in enumerate(doc.tables):
    print(f"\nTable {t_idx}:")
    for r_idx, row in enumerate(table.rows):
        print(f"  Row {r_idx}: {[cell.text.strip() for cell in row.cells]}")
