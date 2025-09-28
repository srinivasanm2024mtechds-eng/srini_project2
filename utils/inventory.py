# utils/inventory.py
import numpy as np
import pandas as pd

__all__ = ["reorder_plan"]

def reorder_plan(inv_df: pd.DataFrame, forecast_df: pd.DataFrame, z_score, min_lt: float = 1.0) -> pd.DataFrame:
    """
    Build a reorder plan using forecasted daily demand.
    - inv_df columns: sku, product_name, on_hand, lead_time_days, unit_cost
    - forecast_df columns: sku, date, product_name, pred_qty (daily forecast)
    - z_score: float (preferred) or dict with key 'z'
    Returns DataFrame with columns:
      ['sku','product_name','on_hand','lead_time_days','avg_daily_demand','std_daily_demand',
       'safety_stock','reorder_point','recommended_order_qty','unit_cost','est_order_cost']
    """
    # Accept dict or float for z_score
    if isinstance(z_score, dict):
        z_score = float(z_score.get("z", 1.28))
    else:
        z_score = float(z_score)

    # Ensure proper types
    inv = inv_df.copy()
    inv["lead_time_days"] = pd.to_numeric(inv["lead_time_days"], errors="coerce").fillna(min_lt)
    inv["on_hand"] = pd.to_numeric(inv["on_hand"], errors="coerce").fillna(0)
    inv["unit_cost"] = pd.to_numeric(inv["unit_cost"], errors="coerce").fillna(0)

    # Forecast stats per SKU (daily mean & std)
    f = forecast_df.copy()
    if "date" in f.columns:
        f["date"] = pd.to_datetime(f["date"], errors="coerce")
    f["pred_qty"] = pd.to_numeric(f["pred_qty"], errors="coerce").fillna(0)

    agg = (
        f.groupby(["sku", "product_name"], as_index=False)
         .agg(avg_daily_demand=("pred_qty", "mean"),
              std_daily_demand=("pred_qty", "std"))
    )
    agg["std_daily_demand"] = agg["std_daily_demand"].fillna(0.0)

    # Join with inventory
    df = inv.merge(agg, on=["sku", "product_name"], how="left")
    df["avg_daily_demand"] = pd.to_numeric(df["avg_daily_demand"], errors="coerce").fillna(0.0)
    df["std_daily_demand"] = pd.to_numeric(df["std_daily_demand"], errors="coerce").fillna(0.0)

    # Safety stock & reorder point
    lt = df["lead_time_days"].clip(lower=min_lt).astype(float)
    demand_mu = df["avg_daily_demand"].astype(float)
    demand_sigma = df["std_daily_demand"].astype(float)

    safety_stock = z_score * demand_sigma * np.sqrt(lt)
    reorder_point = demand_mu * lt + safety_stock

    # Recommended order qty
    on_hand = df["on_hand"].astype(float)
    rec_qty = (reorder_point - on_hand).clip(lower=0.0)
    rec_qty = rec_qty.round().astype(int)

    out = pd.DataFrame({
        "sku": df["sku"],
        "product_name": df["product_name"],
        "on_hand": on_hand.astype(int),
        "lead_time_days": lt,
        "avg_daily_demand": demand_mu.round(2),
        "std_daily_demand": demand_sigma.round(2),
        "safety_stock": safety_stock.round(2),
        "reorder_point": reorder_point.round(2),
        "recommended_order_qty": rec_qty,
        "unit_cost": df["unit_cost"].round(2),
    })
    out["est_order_cost"] = (out["recommended_order_qty"] * out["unit_cost"]).round(2)

    # Sort recommended orders first
    out = out.sort_values(["recommended_order_qty", "sku"], ascending=[False, True]).reset_index(drop=True)
    return out
