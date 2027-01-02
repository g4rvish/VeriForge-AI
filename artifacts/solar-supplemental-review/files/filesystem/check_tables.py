
import docx
doc = docx.Document('/filesystem/Bramwick_Commons_Screen_Memo.docx')
for i, table in enumerate(doc.tables):
    print(f"Table {i}")
    for row in table.rows:
        print([cell.text for cell in row.cells])
