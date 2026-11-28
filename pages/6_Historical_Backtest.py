import streamlit as st
import pandas as pd
import yfinance as yf
from historical_signal_engine import historical_signal
from backtest_engine import simulate_trade, summarize_backtest
from portfolio_engine import simulate_portfolio
from monitoring_engine import monitor_trade
try:
    from market_regime import detect_market_regime, historical_regime_series
except ImportError as import_error:
    # Keep the backtest usable if optional regime module import fails.
    st.warning(f"Market-regime module unavailable; regime labels will be UNKNOWN. ({str(import_error)[:160]})")
    def detect_market_regime():
        return {"regime": "UNKNOWN", "details": {}, "issues": ["Market regime module import failed"], "message": "Regime classification disabled for this session."}
    def historical_regime_series(benchmark_close):
        close = pd.to_numeric(benchmark_close, errors="coerce").dropna().sort_index()
        return pd.Series("UNKNOWN", index=close.index)

st.title("🧪 Historical Strategy Backtest")
st.caption("Research-only backtest for NSE/BSE cash equities. Data availability and survivorship bias limit conclusions.")

with st.expander("Market regime context (live benchmark snapshot)",expanded=False):
    try:
        regime=detect_market_regime()
        st.metric("Current regime",regime.get("regime","UNKNOWN"))
        if regime.get("details"):
            st.dataframe(pd.DataFrame(regime["details"]).T,use_container_width=True)
        if regime.get("issues"): st.warning("Benchmark data issues: "+"; ".join(regime["issues"]))
        st.caption(regime.get("message","")+" Snapshot context only; it does not filter historical trades or forecast performance.")
    except Exception as e: st.warning("Regime snapshot unavailable: "+str(e)[:180])
up=st.file_uploader("Upload stock universe CSV or Excel (or scanner report)",type=["csv","xlsx","xls"])
if up:
    frames = {'CSV': pd.read_csv(up)} if up.name.lower().endswith('.csv') else pd.read_excel(up, sheet_name=None)
    aliases = ['symbol','ticker','tradingsymbol','trading symbol','stock symbol','scrip','scrip code','stock','stocks']
    found=[]
    for sheet, frame in frames.items():
        frame.columns=[str(c).strip().lower().replace('_',' ').replace('-',' ') for c in frame.columns]
        col=next((c for c in frame.columns if c in aliases),None)
        if col:
            excol=next((c for c in frame.columns if c in ['exchange','exch']),None)
            temp=pd.DataFrame({'symbol':frame[col]})
            temp['exchange']=frame[excol] if excol else 'NSE'
            found.append(temp)
    if not found:
        st.error("No recognizable stock-symbol column found. Expected Symbol, Ticker, Trading Symbol, or Scrip.")
    else:
        uni=pd.concat(found,ignore_index=True)
        uni['symbol']=uni['symbol'].astype(str).str.strip().str.upper()
        uni['exchange']=uni['exchange'].astype(str).str.strip().str.upper()
        uni.loc[~uni['exchange'].isin(['NSE','BSE']),'exchange']='NSE'
        uni=uni[~uni['symbol'].isin(['', 'NAN', 'NONE', 'NULL', '<NA>'])].drop_duplicates()
        st.success(f"Recognized {len(uni)} symbols across uploaded sheet(s).")
        with st.expander("Preview detected symbols"):
            st.dataframe(uni.head(30),hide_index=True,use_container_width=True)
        limit=st.number_input("Maximum symbols for this run",min_value=1,max_value=300,value=min(30,len(uni)))
        if st.button("Run historical test",type="primary"):
            outcomes=[]; signals=[]; failures=[]; progress=st.progress(0); batch=uni.head(int(limit))
            regime_series=None; regime_issue=''
            try:
                bench=yf.download('^NSEI',period='5y',interval='1d',auto_adjust=True,progress=False,threads=False)
                if bench is not None and not bench.empty:
                    if isinstance(bench.columns,pd.MultiIndex): bench.columns=bench.columns.get_level_values(0)
                    regime_series=historical_regime_series(bench['Close'])
                else: regime_issue='Nifty historical benchmark unavailable'
            except Exception as re: regime_issue=str(re)[:160]
            
            for ix,row in enumerate(batch.itertuples(index=False),start=1):
                sym=str(row.symbol).strip().upper(); exch=str(row.exchange).upper().strip(); base_sym=sym.removesuffix('.NS').removesuffix('.BO'); tickers=[base_sym+('.NS' if exch=='NSE' else '.BO'),base_sym+('.BO' if exch=='NSE' else '.NS')]
                try:
                    df=None; download_errors=[]
                    for ticker in tickers:
                        try:
                            candidate=yf.download(ticker,period='5y',interval='1d',auto_adjust=True,progress=False,threads=False)
                            if candidate is not None and not candidate.empty:
                                df=candidate; break
                        except Exception as de: download_errors.append(f'{ticker}: {str(de)[:90]}')
                    if df is not None and not df.empty:
                        if isinstance(df.columns,pd.MultiIndex): df.columns=df.columns.get_level_values(0)
                        df=df.dropna(subset=['Open','High','Low','Close','Volume'])
                        for pos in range(54,len(df)-1):
                            sig=historical_signal(df,pos)
                            if not sig: continue
                            sig['symbol']=sym; sig['exchange']=exch; sig['market_regime']=str(regime_series.loc[pd.to_datetime(sig['signal_date'])]) if regime_series is not None and pd.to_datetime(sig['signal_date']) in regime_series.index else 'UNKNOWN'; signals.append(sig)
                            fwd=df.iloc[pos+1:].reset_index(); fwd=fwd.rename(columns={fwd.columns[0]:'Date'})
                            result=simulate_trade(sig['signal_date'],sig['entry'],sig['stop_loss'],[sig['target1'],sig['target2'],sig['target3']],fwd,max_bars=60)
                            if result.get('status') not in ('INVALID','INVALID_DATA','NO_FORWARD_DATA'):
                                result.update({'symbol':sym,'exchange':exch,'signal_date':sig['signal_date'],'entry_date':sig['entry_date'],'signal_close':sig['signal_close'],'atr14_signal':sig['atr14_signal'],'score':sig['score'],'tier':sig['tier'],'market_regime':sig.get('market_regime','UNKNOWN'),'rsi14':sig['rsi14'],'volume_ratio':sig['volume_ratio'],'breakout20':sig['breakout20'],'sma20':sig['sma20'],'sma50':sig['sma50'],'target1':sig['target1'],'target2':sig['target2'],'target3':sig['target3']}); path_rows=fwd.copy(); path_rows['Date']=pd.to_datetime(path_rows['Date']); path_rows=path_rows[path_rows['Date']<=pd.to_datetime(result['exit_date'])]; result['price_path']=[{'date':str(pd.Timestamp(b['Date']).date()),'close':float(b['Close'])} for _,b in path_rows.iterrows() if pd.notna(b['Close'])]; stage_bars=fwd.copy(); stage_bars['Date']=pd.to_datetime(stage_bars['Date']); stage_bars=stage_bars[stage_bars['Date']>=pd.to_datetime(sig['entry_date'])].head(60); stage=monitor_trade(sig['entry_date'],sig['entry'],sig['stop_loss'],[sig['target1'],sig['target2'],sig['target3']],stage_bars); result['staged_status']=stage.get('status'); result['staged_realized_pnl_per_10000']=stage.get('realized_pnl'); result['staged_remaining_qty']=stage.get('remaining_quantity'); result['staged_events']=stage.get('events',[]); result['staged_note']=stage.get('note',''); result['staged_bar_path']=stage_bars[['Date','Open','High','Low','Close']].to_dict('records'); outcomes.append(result)
                    else: failures.append(f'{sym} ({exch}): no data from tickers {tickers}')
                except Exception as e: failures.append(f'{sym} ({exch}): {str(e)[:180]}')
                progress.progress(ix/int(limit))
            st.session_state['bt_signals']=signals; st.session_state['bt_outcomes']=outcomes; st.session_state['bt_failures']=failures
            st.success(f"Completed: {len(signals)} signals | {len(outcomes)} simulated trades | {len(failures)} failures")
if st.session_state.get('bt_failures'):
    with st.expander('View data failures'):
        st.write(st.session_state['bt_failures'])
if 'bt_outcomes' in st.session_state:
    trades=pd.DataFrame(st.session_state['bt_outcomes']); sigs=pd.DataFrame(st.session_state.get('bt_signals',[]))
    if trades.empty: st.warning("No trade outcomes available in this run.")
    else:
        stats=summarize_backtest(trades.to_dict('records'))
        c=st.columns(4); c[0].metric("Trades",stats['trades']); c[1].metric("Win rate",f"{stats['win_rate_pct']}%"); c[2].metric("Profit factor",stats['profit_factor']); c[3].metric("Per-share P&L sum",stats['total_pnl_per_share_sum'])
        st.caption("P&L sums per-share outcomes across trades (not portfolio returns). Fees, slippage, position sizing, overlapping trades and dividends are excluded.")
        st.subheader("Staged TP1 / TP2 / TP3 monitor (OHLC simulation)")
        if 'staged_status' in trades.columns:
            stcols=st.columns(3); stcols[0].metric('Staged trade records',int(trades['staged_status'].notna().sum())); stcols[1].metric('Closed / target completions',int(trades['staged_status'].isin(['STOP','TARGETS_COMPLETED']).sum())); stcols[2].metric('Open at data end',int((trades['staged_status']=='OPEN').sum()))
            staged_view=trades[['symbol','signal_date','entry_date','staged_status','staged_realized_pnl_per_10000','staged_remaining_qty','staged_events']].copy()
            st.dataframe(staged_view,hide_index=True,use_container_width=True)
            st.download_button('Download staged-monitor outcomes CSV',staged_view.drop(columns=['staged_events']).to_csv(index=False),file_name='staged_monitor_outcomes.csv')
            st.caption('Standalone staged monitor applies equal-third exits by default, conservative stop-first OHLC handling and breakeven after TP1. P&L is illustrative for a default 10,000-share model; it is not linked to portfolio sizing yet. It is shown separately from the existing single-exit portfolio simulation.')
        else: st.info('Staged monitoring data not available in these stored outcomes; rerun the backtest.')
        st.subheader("Backtest quality report")
        avg_expectancy=float(pd.to_numeric(trades.get('pnl_per_share',pd.Series(dtype=float)),errors='coerce').mean()) if 'pnl_per_share' in trades else 0.0
        qcols=st.columns(3); qcols[0].metric("Sample size",len(trades)); qcols[1].metric("Expectancy/share",f"₹{avg_expectancy:.2f}"); qcols[2].metric("Profit factor",stats.get('profit_factor','N/A'))
        quality_flags=[]
        if len(trades)<100: quality_flags.append("Small sample: fewer than 100 simulated trades.")
        elif len(trades)<300: quality_flags.append("Moderate sample: fewer than 300 trades; uncertainty remains.")
        if float(stats.get('profit_factor',0) or 0)<=1: quality_flags.append("Profit factor is at or below 1.0; gross losses equal/exceed gross gains.")
        if avg_expectancy<=0: quality_flags.append("Average per-share expectancy is not positive.")
        if st.session_state.get('bt_failures'): quality_flags.append(f"Data failures: {len(st.session_state.get('bt_failures',[]))} symbol(s) failed; sample coverage is incomplete.")
        if quality_flags:
            for flag in quality_flags: st.warning(flag)
        else: st.info("Basic metrics pass these screening thresholds only; this is not proof of predictive edge.")
        st.caption("Quality screening is descriptive, not statistical validation. It does not correct survivorship bias, multiple-testing bias, market-regime dependence or incomplete price histories.")
        st.subheader('Historical market-regime breakdown (point-in-time)')
        if 'market_regime' in trades.columns and 'pnl_per_share' in trades.columns:
            regime_stats=trades.groupby('market_regime',dropna=False).agg(trades=('pnl_per_share','count'),win_rate=('pnl_per_share',lambda x: round((pd.to_numeric(x,errors='coerce')>0).mean()*100,2)),mean_pnl_per_share=('pnl_per_share','mean')).reset_index()
            regime_stats['mean_pnl_per_share']=regime_stats['mean_pnl_per_share'].round(2)
            st.dataframe(regime_stats,hide_index=True,use_container_width=True)
            st.caption('Nifty regime at each signal date is derived from closes and rolling averages available through that date only. UNKNOWN labels remain unclassified; grouping is descriptive, not causal.')
        else: st.info('Regime tags unavailable for stored outcomes; rerun historical backtest.')
        st.subheader("Chronological holdout check (70/30)")
        if 'signal_date' in trades.columns and 'pnl_per_share' in trades.columns:
            chrono=trades.copy(); chrono['signal_date']=pd.to_datetime(chrono['signal_date'],errors='coerce'); chrono=chrono.dropna(subset=['signal_date']).sort_values('signal_date')
            unique_dates=chrono['signal_date'].drop_duplicates().sort_values()
            cut_date_index=int(len(unique_dates)*0.70)
            if len(chrono)>=20 and cut_date_index>0 and cut_date_index<len(unique_dates):
                split_date=unique_dates.iloc[cut_date_index]
                train=chrono[chrono['signal_date']<split_date]; hold=chrono[chrono['signal_date']>=split_date]
                def segment_metrics(seg):
                    p=pd.to_numeric(seg['pnl_per_share'],errors='coerce').dropna(); win=p[p>0]; loss=p[p<0]
                    pf=float(win.sum()/abs(loss.sum())) if loss.sum()!=0 else (float('inf') if len(win) else 0)
                    return len(p),round(float(p.mean()),2) if len(p) else 0,round(pf,2) if pf!=float('inf') else '∞',round(float((p>0).mean()*100),1) if len(p) else 0
                m1=segment_metrics(train);m2=segment_metrics(hold)
                hcols=st.columns(4);hcols[0].metric('Train trades',m1[0]);hcols[1].metric('Train expectancy/share',f'₹{m1[1]}');hcols[2].metric('Holdout trades',m2[0]);hcols[3].metric('Holdout expectancy/share',f'₹{m2[1]}')
                st.write({'Train profit factor':m1[2],'Train win rate %':m1[3],'Holdout profit factor':m2[2],'Holdout win rate %':m2[3]})
                st.caption("Chronological split is descriptive only; overlapping signals, multiple testing and data bias remain.")
            else: st.info("At least 20 dated trades are needed for a basic chronological split.")
        else: st.info("Dated trade results are needed for the chronological split.")

        st.warning("Signals may overlap in time, including multiple trades in the same stock. These results are signal-level research, not portfolio performance.")
        st.subheader("Portfolio simulation (non-overlapping, risk-sized)")
        capital=st.number_input("Starting capital (₹)",min_value=10000,value=100000,step=10000,key="bt_capital")
        risk=st.slider("Risk per trade (% of equity)",min_value=0.1,max_value=2.0,value=0.5,step=0.1,key="bt_risk")
        alloc=st.slider("Max allocation per trade (% of equity)",min_value=5,max_value=50,value=20,step=5,key="bt_alloc")
        maxpos=st.slider("Maximum simultaneous positions",min_value=1,max_value=10,value=5,key="bt_maxpos")
        st.subheader("Staged-exit portfolio simulation (TP1 / TP2 / TP3)")
        from staged_portfolio_engine import simulate_staged_portfolio
        staged_port=simulate_staged_portfolio(trades.to_dict("records"),starting_capital=float(capital),risk_pct=float(risk)/100,max_allocation_pct=float(alloc)/100,max_positions=int(maxpos))
        ss=staged_port["summary"]; sc=st.columns(4); sc[0].metric("Staged ending capital",f"₹{ss.get('ending_capital',capital):,.0f}"); sc[1].metric("Staged return",f"{ss.get('return_pct',0)}%"); sc[2].metric("Staged trades",ss.get("trade_count",0)); sc[3].metric("Staged win rate",f"{ss.get('win_rate_pct',0)}%")
        st.caption("Staged research simulation using OHLC fills and risk-sized integer shares. Close-marked curve; simplified capital recycling; no costs, taxes or slippage.")
        if staged_port.get("equity_curve"):
            st.subheader("Staged portfolio daily equity curve")
            st.line_chart(pd.DataFrame(staged_port["equity_curve"]).set_index("date")["equity"])
            st.caption(f"Close-marked maximum drawdown: {ss.get('max_drawdown_pct',0)}%. Drawdown is based on available daily closes, not intraday portfolio exposure.")
        if staged_port.get("trades"):
            try:
                from sector_exposure import portfolio_sector_exposure
                exposure=portfolio_sector_exposure(staged_port["trades"],starting_capital=float(capital))
                st.subheader("Staged portfolio sector exposure")
                if exposure.empty: st.info("Sector exposure unavailable; valid position records not found.")
                else: st.dataframe(exposure,hide_index=True,use_container_width=True)
                st.caption("Sector tags use the uploaded trade data when available; otherwise Unknown. Risk is measured to the initial stop and does not reflect gap risk.")
            except Exception as e: st.warning("Sector exposure unavailable: "+str(e)[:160])
        if staged_port.get("equity_curve"):
            try:
                curve=pd.DataFrame(staged_port["equity_curve"]); curve["date"]=pd.to_datetime(curve["date"]); curve=curve.sort_values("date")
                if len(curve)>=2:
                    bench=yf.download("^NSEI",start=curve.date.min().strftime("%Y-%m-%d"),end=(curve.date.max()+pd.Timedelta(days=1)).strftime("%Y-%m-%d"),auto_adjust=True,progress=False)
                    if not bench.empty:
                        close=bench["Close"]
                        if isinstance(close,pd.DataFrame): close=close.iloc[:,0]
                        b=pd.DataFrame({"date":pd.to_datetime(close.index).tz_localize(None) if getattr(close.index,"tz",None) is not None else pd.to_datetime(close.index),"close":close.values}).dropna().sort_values("date")
                        aligned=pd.merge_asof(curve,b,on="date",direction="backward").dropna(subset=["close"])
                        if len(aligned)>=2:
                            base=float(aligned.close.iloc[0]); aligned["nifty_equity"]=float(capital)*aligned.close/base
                            comparison=pd.DataFrame({"date":aligned.date,"Portfolio equity":aligned.equity,"Nifty buy-and-hold equity":aligned.nifty_equity}).set_index("date")
                            st.subheader("Portfolio vs Nifty 50 (aligned dates)"); st.line_chart(comparison)
                            st.caption("Benchmark is Nifty 50 buy-and-hold normalized to starting capital on the first matched date. This comparison excludes portfolio trading costs and dividends; Nifty index returns are price-index returns.")
            except Exception as e: st.warning("Nifty comparison unavailable: "+str(e)[:160])
        if abs(float(ss.get("ending_capital",capital))-float(capital)-float(ss.get("net_pnl",0)))>0.01: st.error("Staged accounting reconciliation failed.")
        else: st.success("Staged P&L reconciliation passed: starting capital + net P&L = ending capital.")
        if staged_port.get("skipped_trades"): st.warning(f"Staged simulation skipped {len(staged_port['skipped_trades'])} candidates; see table below.")
        if staged_port.get("trades"): st.dataframe(pd.DataFrame(staged_port["trades"]),hide_index=True,use_container_width=True)
        if staged_port.get("skipped_trades"): st.dataframe(pd.DataFrame(staged_port["skipped_trades"]),hide_index=True,use_container_width=True)
        st.download_button("Download staged portfolio CSV",pd.DataFrame(staged_port.get("trades",[])).to_csv(index=False),file_name="staged_portfolio_results.csv")
        st.download_button("Download staged skip report CSV",pd.DataFrame(staged_port.get("skipped_trades",[])).to_csv(index=False),file_name="staged_portfolio_skips.csv")

        port=simulate_portfolio(trades.to_dict("records"),starting_capital=float(capital),risk_pct=float(risk)/100,max_allocation_pct=float(alloc)/100,max_positions=int(maxpos))
        ps=port["summary"]; pm=st.columns(4); pm[0].metric("Ending capital",f"₹{ps['ending_capital']:,.0f}"); pm[1].metric("Portfolio return",f"{ps['return_pct']}%"); pm[2].metric("Portfolio PF",ps['profit_factor']); pm[3].metric("Max drawdown",f"{ps['max_drawdown_pct']}%")
        st.caption("Approximate daily mark-to-market simulation: one active trade per symbol, risk-sized, capped position allocation and concurrent positions. Daily marks use supplied close paths; exit dates use simulated fills. No fees, taxes, slippage or dividends.")
        st.caption("Portfolio engine v4 — daily close mark-to-market; exit dates use simulated fills.")
        if ps.get("skipped_trade_count",0):
            st.warning("Portfolio simulation skipped "+str(ps.get('skipped_trade_count',0))+" candidate(s): "+str(ps.get('skip_reasons',{})))
            if port.get("skipped_trades"): st.dataframe(pd.DataFrame(port["skipped_trades"]),hide_index=True,use_container_width=True)
        if abs(float(ps['ending_capital'])-float(capital)-float(ps['net_pnl']))>0.01:
            st.error("Accounting validation failed — inspect before trusting these results.")
        else:
            st.success("Accounting validation passed: starting capital + net P&L = ending capital.")
        if port.get('equity_curve'):
            st.subheader("Daily mark-to-market portfolio equity curve")
            ec=pd.DataFrame(port['equity_curve']).set_index('date')
            st.line_chart(ec)
            st.caption("Drawdown reflects daily closing-price marks for active positions (not intraday marks). Exit dates use simulated exit fills.")

        if port["trades"]: st.dataframe(pd.DataFrame(port["trades"]),hide_index=True,use_container_width=True)
        st.subheader("Outcome distribution")
        st.bar_chart(trades['status'].value_counts())
        st.subheader("Trades")
        st.dataframe(trades,hide_index=True,use_container_width=True)
        st.download_button("Download trade results CSV",trades.to_csv(index=False),file_name="historical_backtest_results.csv")
        if not sigs.empty: st.subheader("Generated signals"); st.dataframe(sigs,hide_index=True,use_container_width=True); st.download_button("Download signals CSV",sigs.to_csv(index=False),file_name="historical_signals.csv")
else:
    st.info("Upload a universe file to start. Use modest symbol batches first; Yahoo historical data may be incomplete.")
