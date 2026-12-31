import pandas as pd
df_irr = pd.read_excel('output/DSR_Irrigation_Demand_Worksheet_Revised.xlsx', sheet_name='Trees')
print(df_irr.columns)
print(df_irr.to_string())
