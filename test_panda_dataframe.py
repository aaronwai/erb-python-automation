import pandas as pd
import importlib.util
from pathlib import Path

# 載入 29. panda_dataframe.py 的 DataFrameOperations 類別
spec = importlib.util.spec_from_file_location(
    "panda_dataframe", Path(__file__).parent / "29. panda_dataframe.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
DataFrameOperations = mod.DataFrameOperations

df = pd.read_csv("sample_employees.csv")
extra = pd.read_csv("sample_employees_extra.csv")
ops = DataFrameOperations(df)

print("=" * 60)
print("載入資料:", df.shape, "列:", df.columns.tolist())

print("\n[1] select_columns(['name', 'department', 'salary'])")
print(ops.select_columns(['name', 'department', 'salary']).head(3))

print("\n[2] query_data(\"salary > 80000 and department == 'IT'\")")
print(ops.query_data("salary > 80000 and department == 'IT'"))

print("\n[3] filter_rows(salary > 50000)")
print(ops.filter_rows(df['salary'] > 50000)[['name', 'salary']].head(5))

print("\n[4] filter_examples()")
f = ops.filter_examples()
for k, v in f.items():
    print(f"  {k}: {len(v)} 列")

print("\n[5] sort_examples() -> 前 3 筆 salary 排名")
print(ops.sort_examples()[['name', 'department', 'salary', 'salary_rank']].head(3))

print("\n[6] groupby_examples() -> named_agg")
print(ops.groupby_examples()['named_agg'])

print("\n[7] merge_examples(extra) -> 各合併結果列數")
m = ops.merge_examples(extra)
for k, v in m.items():
    print(f"  {k}: {v.shape}")

print("\n[8] pivot_examples() -> pivot")
print(ops.pivot_examples()['pivot'])

print("\n測試完成 ✅")
