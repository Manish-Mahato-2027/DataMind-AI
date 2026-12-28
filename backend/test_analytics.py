import pytest
import analytics

df = analytics.load("s.csv", open("../datasets/sales.csv", "rb").read())

def test_top_product():
    out = analytics.run_sql(df, "SELECT product, units_sold*price r FROM data ORDER BY r DESC LIMIT 1")
    assert out.iloc[0].tolist() == ["Laptop", 5_000_000]

@pytest.mark.parametrize("sql", ["DROP TABLE data", "SELECT 1; SELECT 2",
                                 "SELECT * FROM read_csv('/etc/passwd')"])
def test_unsafe(sql):
    with pytest.raises(Exception):
        analytics.run_sql(df, sql)
