def portfolio_sector_exposure(positions, starting_capital=100000.0):
    """Aggregate position capital and initial-stop risk by sector.
    positions: records containing symbol, quantity, entry, stop, and sector.
    """
    import pandas as pd
    if starting_capital <= 0: raise ValueError('starting_capital must be positive')
    df=pd.DataFrame(positions)
    cols=['sector','position_value','position_value_pct','initial_risk','initial_risk_pct','symbols']
    if df.empty: return pd.DataFrame(columns=cols)
    required={'quantity','entry','stop'}
    if not required.issubset(df.columns): raise ValueError('Missing position fields')
    df['sector']=df.get('sector',pd.Series('Unknown',index=df.index)).fillna('Unknown').astype(str)
    for c in ['quantity','entry','stop']: df[c]=pd.to_numeric(df[c],errors='coerce')
    df=df.dropna(subset=['quantity','entry','stop'])
    df=df[(df.quantity>0)&(df.entry>0)&(df.stop>0)&(df.stop<df.entry)]
    df['position_value']=df.quantity*df.entry; df['initial_risk']=df.quantity*(df.entry-df.stop)
    out=df.groupby('sector',dropna=False).agg(position_value=('position_value','sum'),initial_risk=('initial_risk','sum'),symbols=('symbol',lambda x: ', '.join(sorted(set(map(str,x))))) if 'symbol' in df.columns else ('sector','count')).reset_index()
    out['position_value_pct']=100*out.position_value/starting_capital; out['initial_risk_pct']=100*out.initial_risk/starting_capital
    return out[cols].sort_values('position_value',ascending=False).reset_index(drop=True)
