import pandas as pd
df_water = pd.read_excel('output/DSR_Ph3_Water_Budget_Revised.xlsx', sheet_name='Totals')
print(df_water.to_string())
