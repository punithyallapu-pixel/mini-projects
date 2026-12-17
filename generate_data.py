import csv
import random
from datetime import date, timedelta

random.seed(42)  # same data every run
prices = {"Electronics": 15000, "Furniture": 8000, "Clothing": 1200, "Grocery": 300}
people = ["Asha", "Ravi", "Meena", "Karthik", "Priya", "Suresh"]

with open("data/sales_transactions.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["order_id", "order_date", "region", "product_category", "units", "unit_price", "salesperson"])
    for i in range(1, 251):
        cat = random.choice(list(prices))
        w.writerow([f"ORD{i:04d}", date(2025, 1, 1) + timedelta(days=random.randrange(365)),
                    random.choice(["North", "South", "East", "West"]), cat,
                    random.randint(1, 20), prices[cat], random.choice(people)])
