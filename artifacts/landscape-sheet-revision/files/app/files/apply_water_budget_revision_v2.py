import pandas as pd

water_budget = pd.ExcelFile('Reports-Studies/DSR_Ph3_Water_Budget.xlsx')
new_water_budget = pd.ExcelWriter('Reports-Studies/DSR_Ph3_Water_Budget_Revised.xlsx')

for sheet in water_budget.sheet_names:
    df = pd.read_excel(water_budget, sheet_name=sheet)
    if sheet == 'Hydrozones':
        df.loc[5, 'Unnamed: 5'] = 1.37
        df.loc[5, 'Hydrozone'] = 'HZ-3 Trees (224 trees x 2,000 gal/tree/yr)'
    if sheet == 'Totals':
        df.loc[5, 'Unnamed: 1'] = 1.37
        df.loc[6, 'Unnamed: 1'] = 4.20
        df.loc[9, 'Phase 3 Landscape Water Budget — Totals'] = 'Total Applied Water = 4.20 acre-feet per year.'
        # df.loc[9, 'Unnamed: 1'] = None # Clean up old text
    df.to_excel(new_water_budget, sheet_name=sheet, index=False)
new_water_budget.close()
