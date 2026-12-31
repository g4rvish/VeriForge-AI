import pandas as pd

# Load the original files
turf_tab = pd.ExcelFile('Design-Drafting/Landscape/DSR_Ph3_Turf_Planting_Tabulation.xlsx')
irrigation_demand = pd.ExcelFile('Reports-Studies/DSR_Irrigation_Demand_Worksheet.xlsx')

# Modify Turf_Planting_Tabulation.xlsx
new_turf_tab = pd.ExcelWriter('Design-Drafting/Landscape/DSR_Ph3_Turf_Planting_Tabulation_Revised.xlsx')
for sheet in turf_tab.sheet_names:
    df = pd.read_excel(turf_tab, sheet_name=sheet)
    if sheet == 'Frontage & Trees':
        # Update Row 18: Street frontage subtotal
        df.loc[18, 'Unnamed: 4'] = 208
        # Update Row 19: Total
        df.loc[19, 'Unnamed: 4'] = 224
    df.to_excel(new_turf_tab, sheet_name=sheet, index=False)
new_turf_tab.close()

# Modify DSR_Irrigation_Demand_Worksheet.xlsx
new_irrigation = pd.ExcelWriter('Reports-Studies/DSR_Irrigation_Demand_Worksheet_Revised.xlsx')
for sheet in irrigation_demand.sheet_names:
    df = pd.read_excel(irrigation_demand, sheet_name=sheet)
    if sheet == 'Trees':
        # Ensure column is object type to hold strings
        df['Unnamed: 0'] = df['Unnamed: 0'].astype(object)
        # Update row 4: Street frontage trees
        df.loc[4, 'Unnamed: 4'] = 208
        df.loc[4, 'Unnamed: 5'] = 208 * 2000
        # Update row 7: Tree Subtotal
        df.loc[7, 'Unnamed: 4'] = 224
        df.loc[7, 'Unnamed: 5'] = 224 * 2000
        # Update row 10: Calculation text
        df.loc[10, 'Unnamed: 0'] = '224 trees x 2,000 gallons per tree per year = 448,000 gallons per year (208 street + 6 entry monument + 10 park interior, per L-1)'
    df.to_excel(new_irrigation, sheet_name=sheet, index=False)
new_irrigation.close()
