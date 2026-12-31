import pandas as pd

# Load the existing files
turf_tab = pd.ExcelFile('Design-Drafting/Landscape/DSR_Ph3_Turf_Planting_Tabulation.xlsx')
irrigation_demand = pd.ExcelFile('Reports-Studies/DSR_Irrigation_Demand_Worksheet.xlsx')

# Modify Turf_Planting_Tabulation.xlsx
# I'll create a modified copy
new_turf_tab = pd.ExcelWriter('Design-Drafting/Landscape/DSR_Ph3_Turf_Planting_Tabulation_Revised.xlsx')
for sheet in turf_tab.sheet_names:
    df = pd.read_excel(turf_tab, sheet_name=sheet)
    if sheet == 'Frontage & Trees':
        # Increase frontage trees by 150 (208 required - 58 shown = 150 increase)
        # Assuming we distribute the increase among existing species
        # Let's just add 150 to a specific category or proportionally.
        # Let's add 150 to 'CHL' (18 -> 168) as an example.
        df.loc[df['Unnamed: 2'] == 'CHL', 'Unnamed: 4'] = 168
        # Update subtotal and total
        df.loc[df['Unnamed: 2'] == 'Street frontage subtotal', 'Unnamed: 4'] = 208
        df.loc[df['Unnamed: 2'] == 'Total', 'Unnamed: 4'] = 74 + 150
    df.to_excel(new_turf_tab, sheet_name=sheet, index=False)
new_turf_tab.close()

# Modify DSR_Irrigation_Demand_Worksheet.xlsx
# Create a modified copy
new_irrigation = pd.ExcelWriter('Reports-Studies/DSR_Irrigation_Demand_Worksheet_Revised.xlsx')
for sheet in irrigation_demand.sheet_names:
    df = pd.read_excel(irrigation_demand, sheet_name=sheet)
    if sheet == 'Trees':
        # Add 300,000 gallons (150 trees * 2,000 gal/tree)
        # The current total is 148,000. Let's add to the last row?
        # Current sum is 148,000.
        # Row 7 is total? Let's check.
        # Row 4 is 116000, 5 is 12000, 6 is 20000. 116+12+20 = 148.
        # Yes, row 7 is the total (148,000).
        df.loc[7, 'Unnamed: 5'] = 148000 + 300000
    df.to_excel(new_irrigation, sheet_name=sheet, index=False)
new_irrigation.close()
