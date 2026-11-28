def simulate_staged_portfolio(trades, starting_capital=100000.0, risk_pct=0.005, max_allocation_pct=0.20, max_positions=5):
    import pandas as pd
    from monitoring_engine import monitor_trade
    rows=pd.DataFrame(trades)
    summary0={'starting_capital':float(starting_capital),'ending_capital':float(starting_capital),'net_pnl':0.0,'return_pct':0.0,'trade_count':0,'win_rate_pct':0.0,'profit_factor':0.0,'method':'Staged OHLC exits; approximate capital recycling; no costs'}
    if rows.empty: return {'summary':summary0,'trades':[],'skipped_trades':[],'equity_curve':[]}
    if not {'entry_date','symbol','entry','stop','target1','target2','target3','staged_bar_path'}.issubset(rows.columns): return {'summary':summary0,'trades':[],'skipped_trades':[{'reason':'Missing required fields'}],'equity_curve':[]}
    rows['entry_date']=pd.to_datetime(rows['entry_date'],errors='coerce'); rows=rows.sort_values(['entry_date','symbol'],kind='stable')
    cash=float(starting_capital); active=[]; results=[]; skipped=[]
    for _,row in rows.iterrows():
        ed=row['entry_date']; sym=str(row['symbol']); remain=[]
        for p in active:
            if p['_end']<=ed: cash+=p['capital']+p['net_pnl']; results.append({k:v for k,v in p.items() if k!='_end'} )
            else: remain.append(p)
        active=remain
        reason=None
        if pd.isna(ed): reason='Invalid entry date'
        elif any(p['symbol']==sym for p in active): reason='Already holding same symbol'
        elif len(active)>=int(max_positions): reason='Max concurrent positions reached'
        try: entry=float(row['entry']); stop=float(row['stop'])
        except Exception: entry=stop=0; reason=reason or 'Invalid entry/stop'
        if not reason and (entry<=0 or stop<=0 or stop>=entry): reason='Invalid entry/stop'
        path=pd.DataFrame(row.get('staged_bar_path',[]) or [])
        if not reason and path.empty: reason='Missing OHLC path'
        if not reason and not {'Date','Open','High','Low','Close'}.issubset(path.columns): reason='OHLC path fields missing'
        if reason: skipped.append({'symbol':sym,'entry_date':str(ed),'reason':reason}); continue
        equity=max(0,cash+sum(p['capital']+p['net_pnl'] for p in active)); risk_budget=equity*float(risk_pct); allocation_cap=min(cash,equity*float(max_allocation_pct)); qty=min(int(risk_budget/(entry-stop)),int(allocation_cap/entry))
        if qty<1: skipped.append({'symbol':sym,'entry_date':str(ed.date()),'reason':'Insufficient cash or risk budget for one share'}); continue
        portions=[qty//3,qty//3,qty-2*(qty//3)]
        outcome=monitor_trade(ed,entry,stop,[float(row['target1']),float(row['target2']),float(row['target3'])],path,quantities=portions)
        if outcome.get('status') in ('INVALID','INVALID_DATA','INVALID_ALLOCATIONS'): skipped.append({'symbol':sym,'entry_date':str(ed.date()),'reason':outcome.get('status')}); continue
        pnl=float(outcome.get('realized_pnl',0))+float(outcome.get('unrealized_pnl',0)); end=pd.to_datetime(path['Date'],errors='coerce').max(); ev=outcome.get('events',[])
        if outcome.get('status') in ('STOP','TARGETS_COMPLETED') and ev: end=pd.to_datetime(ev[-1]['date'])
        p={'symbol':sym,'entry_date':str(ed.date()),'end_date':str(end.date()),'entry':entry,'stop':stop,'quantity':qty,'capital':round(qty*entry,2),'realized_pnl':outcome.get('realized_pnl',0),'unrealized_pnl':outcome.get('unrealized_pnl',0),'net_pnl':round(pnl,2),'status':outcome.get('status'),'events':ev,'targets_hit':outcome.get('targets_hit'),'_end':end}
        cash-=qty*entry; active.append(p)
    results.extend({k:v for k,v in p.items() if k!='_end'} for p in active)
    pnl=sum(float(p['net_pnl']) for p in results); wins=[float(p['net_pnl']) for p in results if float(p['net_pnl'])>0]; losses=[float(p['net_pnl']) for p in results if float(p['net_pnl'])<0]
    ending=float(starting_capital)+pnl; summary={**summary0,'ending_capital':round(ending,2),'net_pnl':round(pnl,2),'return_pct':round(pnl/starting_capital*100,2) if starting_capital else 0,'trade_count':len(results),'win_rate_pct':round(100*len(wins)/len(results),2) if results else 0,'profit_factor':round(sum(wins)/abs(sum(losses)),2) if losses else (float('inf') if wins else 0),'skipped_trade_count':len(skipped)}
    return {'trades':results,'skipped_trades':skipped,'summary':summary,'equity_curve':[]}
