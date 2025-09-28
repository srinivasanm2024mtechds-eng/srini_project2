import pandas as pd
from datetime import timedelta
from sklearn.ensemble import RandomForestRegressor

def build_forecast(sales_df, horizon_days=14):
    sales_df = sales_df.copy()
    sales_df["date"] = pd.to_datetime(sales_df["date"])
    base = (sales_df.groupby(["date","sku","product_name"])["qty"]
            .sum().reset_index())

    forecasts = []
    for sku, g in base.groupby("sku"):
        g = g.sort_values("date")
        last_date = g["date"].max()

        if len(g) < 7:
            avg = float(g["qty"].mean())
            for d in range(1, horizon_days + 1):
                forecasts.append({
                    "sku": sku,
                    "product_name": g["product_name"].iloc[0],
                    "date": last_date + timedelta(days=d),
                    "pred_qty": round(max(avg, 0.0), 3)
                })
            continue

        df = g.copy()
        df["dow"] = df["date"].dt.dayofweek
        X = df[["dow"]]
        y = df["qty"].astype(float)

        model = RandomForestRegressor(n_estimators=200, random_state=42)
        model.fit(X, y)

        for d in range(1, horizon_days+1):
            dt = last_date + timedelta(days=d)
            dow = dt.dayofweek
            pred = float(model.predict([[dow]])[0])
            forecasts.append({
                "sku": sku,
                "product_name": g["product_name"].iloc[0],
                "date": dt,
                "pred_qty": round(max(pred, 0.0), 3)
            })

    return pd.DataFrame(forecasts)