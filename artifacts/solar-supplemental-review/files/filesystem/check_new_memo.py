
import docx
doc = docx.Document('/filesystem/Bramwick_Commons_Screen_Memo.docx')
for p in doc.paragraphs:
    print(p.text)
for table in doc.tables:
    for row in table.rows:
        print([cell.text for cell in row.cells])
