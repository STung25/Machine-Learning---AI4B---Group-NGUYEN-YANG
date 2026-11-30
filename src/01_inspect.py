"""Step 1: look at the raw SAPO export before changing anything.

Usage:  python3 src/01_inspect.py data/raw/your_file.xlsx
"""
import sys
import pandas as pd

path = sys.argv[1]

# Read Excel or CSV depending on the file extension.
if path.lower().endswith((".xlsx", ".xls")):
    df = pd.read_excel(path)
else:
    df = pd.read_csv(path)

print("Rows, columns:", df.shape)          # how big is the table?
print("\nColumn names and types:")
print(df.dtypes)                           # text, number or date?
print("\nFirst 5 rows:")
print(df.head())
print("\nMissing values per column:")
print(df.isna().sum())                     # empty cells
print("\nDuplicate rows:", df.duplicated().sum())
