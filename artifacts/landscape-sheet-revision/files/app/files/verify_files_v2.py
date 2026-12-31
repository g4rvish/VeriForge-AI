import pandas as pd
df_turf = pd.read_excel('output/DSR_Ph3_Turf_Planting_Tabulation_Revised.xlsx', sheet_name='Frontage & Trees')
print(f"Street frontage subtotal: {df_turf.loc[18, 'Unnamed: 4']}")
print(f"Total: {df_turf.loc[19, 'Unnamed: 4']}")

df_irr = pd.read_excel('output/DSR_Irrigation_Demand_Worksheet_Revised.xlsx', sheet_name='Trees')
print(f"Irrigation Line 1 Count: {df_irr.loc[4, 'Unnamed: 4']}")
print(f"Irrigation Line 1 Volume: {df_irr.loc[4, 'Unnamed: 5']}")
print(f"Tree Subtotal Count: {df_irr.loc[7, 'Unnamed: 4']}")
print(f"Tree Subtotal Volume: {df_irr.loc[7, 'Unnamed: 5']}")
print(f"Calculation Text: {df_irr.loc[10, 'Unnamed: 0']}")
