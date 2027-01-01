import openpyxl

def list_all_sites(file_path, sheet_name):
    workbook = openpyxl.load_workbook(file_path)
    sheet = workbook[sheet_name]
    
    for row in sheet.iter_rows(min_row=2, values_only=True):
        print(row[2])

print("Active Queue Sites:")
list_all_sites('/filesystem/Queue/2025-07-14_Active_Queue_Report.xlsx', 'Active Queue')
print("\nOn Hold Queue Sites:")
list_all_sites('/filesystem/Queue/2025-07-14_On_Hold_Queue_Report.xlsx', 'Holds')
