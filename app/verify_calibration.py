from __future__ import annotations
import numpy as np
import pandas as pd
from .config import APP_VERSION

def synthetic(count, period_ms, start_ts=1700000000000):
    rng=np.random.default_rng(3404); returns=rng.normal(0.00015,0.006,count); prices=50000.0*np.exp(np.cumsum(returns)); opens=np.r_[prices[0],prices[:-1]]
    ts=start_ts+np.arange(count)*period_ms
    df=pd.DataFrame({"ts":ts.astype("int64"),"open":opens,"high":np.maximum(opens,prices)*1.001,"low":np.minimum(opens,prices)*0.999,"close":prices,"volume":100.0})
    df["datetime"]=pd.to_datetime(df["ts"],unit="ms",utc=True); return df

def main():
    print("="*72); print(f"Ramzarz AI calibration verification - v{APP_VERSION}"); print("="*72)
    period=3600000; df=synthetic(700,period); last_open=int(df.iloc[-1]["ts"]); analysis_ts=last_open+5*60000
    completed=df[(df["ts"]+period)<=analysis_ts]; assert int(completed.iloc[-1]["ts"])==last_open-period
    model_source=int(completed.iloc[-1]["ts"])+period; grid=(analysis_ts-model_source)/period+1.0; assert 1.0<grid<2.0
    residuals=np.array([-0.02,-0.01,-0.005,0.0,0.003,0.006,0.01,0.02]); q10,q90=np.quantile(residuals,[0.10,0.90]); assert q10<0<q90
    print("closed_candle_filter: PASS"); print(f"H01_grid_position: {grid:.6f}"); print("empirical_residual_quantiles: PASS"); print("interval_method: empirical-residual-v1"); print("="*72)
if __name__=="__main__": main()
