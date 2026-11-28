def simulate_staged_portfolio(trades, starting_capital=100000.0, risk_pct=0.005, max_allocation_pct=0.20, max_positions=5):
    import pandas as pd
    from monitoring_engine import monitor_trade
    import math
    if not math.isfinite(float(starting_capital)) or float(starting_capital)<=0: raise ValueError('starting_capital must be finite and positive')
    if not math.isfinite(float(risk_pct)) or float(risk_pct)<=0 or float(risk_pct)>1: raise ValueError('risk_pct must be in (0, 1]')
    if not math.isfinite(float(max_allocation_pct)) or float(max_allocation_pct)<=0 or float(max_allocation_pct)>1: raise ValueError('max_allocation_pct must be in (0, 1]')
    if int(max_positions)<1: raise ValueError('max_positions must be at least 1')
    rows=pd.DataFrame(trades)
    empty={'starting_capital':float(starting_capital),'ending_capital':float(starting_capital),'net_pnl':0.0,'return_pct':0.0,'trade_count':0,'win_rate_pct':0.0,'profit_factor':0.0,'max_drawdown_pct':0.0,'skipped_trade_count':0,'method':'Staged OHLC exits; close-marked daily curve; no costs'}
    if rows.empty: return {'summary':empty,'trades':[],'skipped_trades':[],'equity_curve':[]}
    required={'entry_date','symbol','entry','stop','target1','target2','target3','staged_bar_path'}
    if not required.issubset(rows.columns): return {'summary':empty,'trades':[],'skipped_trades':[{'reason':'Missing required fields'}],'equity_curve':[]}
    rows['entry_date']=pd.to_datetime(rows['entry_date'],errors='coerce'); rows=rows.sort_values(['entry_date','symbol'],kind='stable')
    cash=float(starting_capital); active=[]; results=[]; skipped=[]
    for _,row in rows.iterrows():
        ed=row['entry_date']; sym=str(row['symbol']); remain=[]
        for p in active:
            if p['_end']<ed: cash+=p['capital']+p['net_pnl']; results.append({k:v for k,v in p.items() if k!='_end'} )
            else: remain.append(p)
        active=remain; reason=None
        if pd.isna(ed): reason='Invalid entry date'
        elif any(p['symbol']==sym for p in active): reason='Already holding same symbol'
        elif len(active)>=int(max_positions): reason='Max concurrent positions reached'
        try: entry=float(row['entry']); stop=float(row['stop'])
        except Exception: entry=stop=0; reason=reason or 'Invalid entry/stop'
        if not reason and (not math.isfinite(entry) or not math.isfinite(stop) or entry<=0 or stop<=0 or stop>=entry): reason='Invalid entry/stop'
        path=pd.DataFrame(row.get('staged_bar_path',[]) or [])
        if not reason and (path.empty or not {'Date','Open','High','Low','Close'}.issubset(path.columns)): reason='Missing or invalid OHLC path'
        if not reason:
            path['Date']=pd.to_datetime(path['Date'],errors='coerce'); path=path.dropna(subset=['Date']).sort_values('Date')
            numeric=path[['Open','High','Low','Close']].apply(pd.to_numeric,errors='coerce')
            if path.empty or numeric.isna().any().any() or not numeric.apply(lambda col: col.map(math.isfinite).all()).all(): reason='Invalid OHLC values'
            else: path[['Open','High','Low','Close']]=numeric
        if reason: skipped.append({'symbol':sym,'entry_date':str(ed),'reason':reason}); continue
        equity=max(0,cash+sum(p['capital']+p['net_pnl'] for p in active)); budget=equity*float(risk_pct); cap=min(cash,equity*float(max_allocation_pct)); qty=min(int(budget/(entry-stop)),int(cap/entry))
        if qty<1: skipped.append({'symbol':sym,'entry_date':str(ed.date()),'reason':'Insufficient cash or risk budget for one share'}); continue
        portions=[qty//3,qty//3,qty-2*(qty//3)]; outcome=monitor_trade(ed,entry,stop,[float(row['target1']),float(row['target2']),float(row['target3'])],path,quantities=portions)
        if outcome.get('status') in ('INVALID','INVALID_DATA','INVALID_ALLOCATIONS'): skipped.append({'symbol':sym,'entry_date':str(ed.date()),'reason':outcome.get('status')}); continue
        pnl=float(outcome.get('realized_pnl',0))+float(outcome.get('unrealized_pnl',0)); dates=pd.to_datetime(path['Date'],errors='coerce'); end=dates.max(); ev=outcome.get('events',[])
        if outcome.get('status') in ('STOP','TARGETS_COMPLETED') and ev: end=pd.to_datetime(ev[-1]['date'])
        p={'symbol':sym,'sector':str(row.get('sector','Unknown') or 'Unknown'),'entry_date':str(ed.date()),'end_date':str(end.date()),'entry':entry,'stop':stop,'quantity':qty,'capital':round(qty*entry,2),'realized_pnl':round(float(outcome.get('realized_pnl',0)),2),'unrealized_pnl':round(float(outcome.get('unrealized_pnl',0)),2),'net_pnl':round(pnl,2),'status':outcome.get('status'),'events':ev,'targets_hit':outcome.get('targets_hit'),'_end':end,'_path':path.copy(),'_entry':ed}
        cash-=qty*entry; active.append(p)
    results.extend(active)
    all_results=[{k:v for k,v in p.items() if not k.startswith('_')} for p in results]
    net=sum(float(p['net_pnl']) for p in all_results); wins=[float(p['net_pnl']) for p in all_results if p['net_pnl']>0]; losses=[float(p['net_pnl']) for p in all_results if p['net_pnl']<0]; ending=float(starting_capital)+net
    # Per-trade daily P&L trajectories; carry forward marks on dates when a trade has no bar.
    trajectories=[]; calendar=set()
    for p in results:
        path=p['_path'].copy(); path['Date']=pd.to_datetime(path['Date'],errors='coerce'); path=path[path['Date']>p['_entry']].sort_values('Date')
        q=int(p['quantity']); entry=float(p['entry']); rem=q; realized=0.0; events=p['events']; bydate={}
        for ev in events: bydate.setdefault(pd.Timestamp(ev['date']),[]).append(ev)
        traj={}
        for _,bar in path.iterrows():
            d=pd.Timestamp(bar['Date'])
            for ev in bydate.get(d,[]): realized+=float(ev.get('pnl',0)); rem=max(0,rem-int(ev.get('quantity',0)))
            mark=float(bar['Close']) if rem>0 else entry
            traj[d]=realized+(mark-entry)*rem; calendar.add(d)
        trajectories.append(traj)
    curve=[]; peak=float(starting_capital); maxdd=0.0; last_values=[0.0]*len(trajectories)
    for d in sorted(calendar):
        for i,traj in enumerate(trajectories):
            if d in traj: last_values[i]=traj[d]
        eq=float(starting_capital)+sum(last_values); peak=max(peak,eq); dd=(eq-peak)/peak*100 if peak else 0; maxdd=min(maxdd,dd)
        curve.append({'date':str(d.date()),'equity':round(eq,2),'drawdown_pct':round(dd,2)})
    summary={**empty,'ending_capital':round(ending,2),'net_pnl':round(net,2),'return_pct':round(net/starting_capital*100,2) if starting_capital else 0,'trade_count':len(all_results),'win_rate_pct':round(100*len(wins)/len(all_results),2) if all_results else 0,'profit_factor':round(sum(wins)/abs(sum(losses)),2) if losses else (float('inf') if wins else 0),'max_drawdown_pct':round(maxdd,2),'skipped_trade_count':len(skipped)}
    return {'trades':all_results,'skipped_trades':skipped,'summary':summary,'equity_curve':curve}
