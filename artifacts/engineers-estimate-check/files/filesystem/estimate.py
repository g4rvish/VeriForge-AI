import pandas as pd

# Data from estimate (Section 2)
data = {
    "Item": ["2.04", "2.06", "2.08", "2.30", "2.34", "2.35", "2.39", "2.40", "2.42", "2.44", "2.45", "2.46", "2.99"],
    "Description": ["36-inch RCP", "48-inch RCP", "60-inch RCP", "Catch basin, Type A", "Drop inlet", "Storm drain manhole", "Junction structure", "Headwall", "Riprap", "Detention basin excavation", "Detention basin outlet structure", "Detention basin fencing", "Field connections"],
    "Quantity_Estimate": [870, 687, 1334, 12, 2, 14, 60, 2, 500, 10000, 1, 1400, 1],
    "Unit_Price": [172, 258, 372, 4850, 3900, 6400, 1150, 5400, 86, 9.75, 28000, 34, 2300]
}
df = pd.DataFrame(data)
df["Extended_Cost"] = df["Quantity_Estimate"] * df["Unit_Price"]

print(df)
