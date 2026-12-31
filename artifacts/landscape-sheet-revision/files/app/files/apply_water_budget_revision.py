import pandas as pd

# Load the original files (I'll need to use the original ones, not the already-modified ones)
water_budget = pd.ExcelFile('Reports-Studies/DSR_Ph3_Water_Budget.xlsx')

# Modify DSR_Ph3_Water_Budget.xlsx
# Trees increased from 74 to 224 (an increase of 150)
# Irrigation demand increased by 300,000 gallons per year.
# 300,000 gallons = 300,000 / 325,851 acre-feet ≈ 0.92 acre-feet
# Current Tree Budget: 0.45 ac-ft/yr. New Tree Budget: 0.45 + 0.92 = 1.37 ac-ft/yr
# Total Water Budget: 3.28 + 0.92 = 4.20 ac-ft/yr.

new_water_budget = pd.ExcelWriter('Reports-Studies/DSR_Ph3_Water_Budget_Revised.xlsx')
for sheet in water_budget.sheet_names:
    df = pd.read_excel(water_budget, sheet_name=sheet)
    if sheet == 'Hydrozones':
        # Update Row 5: HZ-3 Trees
        df.loc[5, 'Unnamed: 5'] = 1.37
        # Also need to update the label in Row 5
        df.loc[5, 'Unnamed: 1'] = 'HZ-3 Trees (224 trees x 2,000 gal/tree/yr)'
    if sheet == 'Totals':
        # Update Row 5: HZ-3 Trees
        df.loc[5, 'Unnamed: 1'] = 1.37
        # Update Row 6: Total Applied Water
        df.loc[6, 'Unnamed: 1'] = 4.20
        # Update Row 9: Total Applied Water text
        df.loc[9, 'Unnamed: 1'] = 'Total Applied Water = 4.20 acre-feet per year.'
    df.to_excel(new_water_budget, sheet_name=sheet, index=False)
new_water_budget.close()
