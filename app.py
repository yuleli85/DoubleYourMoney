"""
DoubleYourMoney — A股版 Streamlit 可视化仪表盘
数据来源：akshare（A股真实日线数据）
"""
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import sys
sys.path.insert(0, ".")

from trading.backtest import run_backtest
from trading.signal_generator import get_today_signal, compute_signal
from trading.indicators import add_indicators
from trading.data_fetcher import fetch_history, get_stock_name

# ── 页面配置 ─────────────────────────────────────────────────
st.set_page_config(
    page_title="DoubleYourMoney · A股",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
.big-num { font-size: 2rem; font-weight: 700; }
.green { color: #00d4aa; }
.red   { color: #ff4c6a; }
.gold  { color: #ffd700; }
</style>
""", unsafe_allow_html=True)

# ── A股预设标的 ──────────────────────────────────────────────
A_SHARE_PRESETS = {
    "000001 — 平安银行":  "000001",
    "600036 — 招商银行":  "600036",
    "000858 — 五粮液":    "000858",
    "600519 — 贵州茅台":  "600519",
    "300750 — 宁德时代":  "300750",
    "002594 — 比亚迪":    "002594",
    "600900 — 长江电力":  "600900",
    "000333 — 美的集团":  "000333",
    "601318 — 中国平安":  "601318",
    "688599 — 天合光能":  "688599",
}

# ── 数据拉取（带缓存）───────────────────────────────────────
@st.cache_data(ttl=3600, show_spinner="正在拉取A股数据...")
def load_data(symbol: str, days: int) -> pd.DataFrame:
    return fetch_history(symbol, days=days)

@st.cache_data(ttl=86400, show_spinner=False)
def load_stock_name(symbol: str) -> str:
    return get_stock_name(symbol)

# ── 选股条件计算 ────────────────────────────────────────────
def calc_conditions(df: pd.DataFrame) -> tuple[list, int, str]:
    if len(df) < 62:
        return [], 0, "🟡 数据不足"
    ind   = add_indicators(df)
    last  = df.iloc[-1]
    prev  = ind.iloc[-2]
    cur   = ind.iloc[-1]

    ret       = (last["Close"] - last["Open"]) / last["Open"]
    avg_vol   = df["Volume"].iloc[-21:-1].mean()
    vol_ok    = last["Volume"] > avg_vol * 1.3
    above_ma  = last["Close"] > cur["sma20"]
    uptrend   = cur["sma20"] > cur["sma60"]
    rsi_ok    = cur["rsi14"] < 72
    recent_hi = df["Close"].iloc[-6:-1].max()
    breakout  = last["Close"] > recent_hi
    macd_pos  = (cur["macd"] > 0) or (
                 cur["macd"] > cur["macd_signal"] and
                 prev["macd"] <= prev["macd_signal"])
    bull_bar  = ret > 0.005

    conds = [
        (bull_bar,  "大阳线",       f"今日涨幅 {ret*100:+.2f}%（需 >+0.5%）"),
        (vol_ok,    "量能放大",     f"量比 {last['Volume']/avg_vol:.2f}×（需 >1.3×）"),
        (above_ma,  "价格在SMA20上方", f"收盘 {last['Close']:.2f} / SMA20 {cur['sma20']:.2f}"),
        (uptrend,   "均线多头排列", f"SMA20 {cur['sma20']:.2f} / SMA60 {cur['sma60']:.2f}"),
        (rsi_ok,    "RSI未超买",    f"RSI(14) = {cur['rsi14']:.1f}（需 <72）"),
        (breakout,  "突破近5日高点", f"收盘 {last['Close']:.2f} / 近5日高 {recent_hi:.2f}"),
        (macd_pos,  "MACD多头",     f"MACD = {cur['macd']:.4f}"),
    ]
    score = sum(1 for ok, _, _ in conds if ok)
    sig   = ("🟢 BUY — 明日买入" if score >= 5
             else ("🔴 SELL — 超买警示" if cur["rsi14"] > 78
             else "🟡 HOLD — 观望"))
    return conds, score, sig

# ════════════════════════════════════════════════════════════
# 侧边栏
# ════════════════════════════════════════════════════════════
with st.sidebar:
    st.title("📈 DoubleYourMoney")
    st.caption("A股动量策略 · 实时数据仪表盘")
    st.divider()

    st.subheader("📌 标的选择")
    mode = st.radio("选择方式", ["预设标的", "手动输入代码"], horizontal=True)

    if mode == "预设标的":
        preset_key = st.selectbox("A股标的", list(A_SHARE_PRESETS.keys()))
        symbol = A_SHARE_PRESETS[preset_key]
        display_name = preset_key
    else:
        symbol = st.text_input("输入股票代码（6位）", value="000001",
                                placeholder="如：000001").strip()
        if symbol.isdigit() and len(symbol) == 6:
            sname = load_stock_name(symbol)
            display_name = f"{symbol} — {sname}"
            st.caption(f"📌 {sname}")
        else:
            st.error("请输入正确的6位数字代码")
            st.stop()

    days_back = st.selectbox("回测周期", [365, 500, 730, 1000], index=1,
                              format_func=lambda x: f"最近 {x} 天（约{x//252}年）")

    # ── 实时选股条件 ─────────────────────────────────────────
    _df_pre = load_data(symbol, days_back)
    if _df_pre.empty:
        st.error("数据拉取失败，请检查代码或网络")
        st.stop()

    conds, score, sig_label = calc_conditions(_df_pre)
    score_color = "#00d4aa" if score >= 5 else ("#f39c12" if score >= 3 else "#ff4c6a")

    with st.expander(f"📋 今日选股条件  ({score}/7 满足)", expanded=True):
        st.caption(f"最新交易日：{_df_pre.index[-1].date()}")
        for ok, cname, desc in conds:
            icon  = "✅" if ok else "❌"
            color = "#00d4aa" if ok else "#ff4c6a"
            st.markdown(
                f"<div style='padding:3px 0'>{icon} "
                f"<span style='color:{color};font-weight:600'>{cname}</span>"
                f"<br><span style='color:#aaa;font-size:0.8em;margin-left:18px'>"
                f"{desc}</span></div>",
                unsafe_allow_html=True,
            )
        st.divider()
        st.markdown(
            f"<div style='text-align:center;padding:6px;border-radius:8px;"
            f"background:#1e2130;color:white'>"
            f"满足 <span style='color:{score_color};font-size:1.5em;font-weight:700'>"
            f"{score}</span>/7 &nbsp;→&nbsp; <b>{sig_label}</b></div>",
            unsafe_allow_html=True,
        )

    st.divider()
    st.subheader("⚙️ 策略参数")
    hold_days  = st.slider("持仓天数 T+N", 1, 10, 3)
    capital    = st.number_input("初始资金 (¥)", value=100_000, step=10_000)
    commission = st.slider("手续费率 (%，双边)", 0.0, 0.5, 0.1, 0.05) / 100

    st.divider()
    st.subheader("🔍 多标的扫描列表")
    scan_symbols_input = st.text_area(
        "每行一个代码",
        value="\n".join(A_SHARE_PRESETS.values()),
        height=160,
    )

# ════════════════════════════════════════════════════════════
# 主区域：加载数据 & 回测
# ════════════════════════════════════════════════════════════
df      = _df_pre
result  = run_backtest(df, initial_capital=capital,
                       commission=commission, hold_days=hold_days)
df_ind  = add_indicators(df)
signals = compute_signal(df)

ann       = result["annual_return"]
total     = result["total_return"]
dd        = result["max_drawdown"]
wr        = result["win_rate"]
sh        = result["sharpe"]
eq        = result["equity_curve"]
trades_df = result["trades"]

# ── 标题栏 ───────────────────────────────────────────────────
today_sig  = get_today_signal(df)
sig_icon   = {"BUY": "🟢", "SELL": "🔴", "HOLD": "🟡"}[today_sig]
sig_text   = {"BUY": "明日买入", "SELL": "建议卖出", "HOLD": "暂时观望"}[today_sig]
last_close = df["Close"].iloc[-1]
last_chg   = (df["Close"].iloc[-1] / df["Close"].iloc[-2] - 1) * 100

st.title(f"📊 {display_name}")
h1, h2, h3, h4 = st.columns(4)
h1.metric("今日信号",   f"{sig_icon} {sig_text}")
h2.metric("最新收盘价", f"¥{last_close:.2f}", f"{last_chg:+.2f}%")
h3.metric("数据区间",
          f"{df.index[0].strftime('%Y/%m/%d')} ~ {df.index[-1].strftime('%Y/%m/%d')}")
h4.metric("共计交易日", f"{len(df)} 天")
st.divider()

# ── 核心指标卡 ──────────────────────────────────────────────
c1, c2, c3, c4, c5 = st.columns(5)
goal = "🏆 翻倍！" if ann >= 100 else ("🎯 接近" if ann >= 80 else "")
c1.metric("年化收益率", f"{ann:.1f}%",  goal)
c2.metric("总收益率",   f"{total:.1f}%")
c3.metric("最大回撤",   f"{dd:.1f}%")
c4.metric("胜率",       f"{wr:.1f}%")
c5.metric("夏普比率",   f"{sh:.2f}")
st.divider()

# ════════════════════════════════════════════════════════════
# Tabs
# ════════════════════════════════════════════════════════════
tab1, tab2, tab3, tab4 = st.tabs(
    ["📈 K线 & 信号", "💰 权益曲线", "📋 交易明细", "🔍 多标的扫描"])

# ── TAB1: K线图 ─────────────────────────────────────────────
with tab1:
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True,
        row_heights=[0.55, 0.25, 0.20],
        vertical_spacing=0.03,
        subplot_titles=("K线 + 均线 + 布林带 + 买卖信号", "成交量（手）", "RSI(14)"),
    )
    fig.add_trace(go.Candlestick(
        x=df.index, open=df["Open"], high=df["High"],
        low=df["Low"], close=df["Close"], name="K线",
        increasing_line_color="#e33e3e", decreasing_line_color="#1db954",
    ), row=1, col=1)
    fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["sma20"],
        line=dict(color="#ffd700", width=1.2), name="MA20"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["sma60"],
        line=dict(color="#9b59b6", width=1.2), name="MA60"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["bb_upper"],
        line=dict(color="rgba(100,180,255,0.35)", width=1, dash="dot"),
        name="BB上轨", showlegend=False), row=1, col=1)
    fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["bb_lower"],
        line=dict(color="rgba(100,180,255,0.35)", width=1, dash="dot"),
        fill="tonexty", fillcolor="rgba(100,180,255,0.05)",
        name="BB下轨", showlegend=False), row=1, col=1)

    buy_idx  = df.index[signals == "BUY"]
    sell_idx = df.index[signals == "SELL"]
    if len(buy_idx):
        fig.add_trace(go.Scatter(
            x=buy_idx, y=df.loc[buy_idx, "Low"] * 0.98,
            mode="markers",
            marker=dict(symbol="triangle-up", size=13, color="#e33e3e"),
            name="买入信号",
        ), row=1, col=1)
    if len(sell_idx):
        fig.add_trace(go.Scatter(
            x=sell_idx, y=df.loc[sell_idx, "High"] * 1.02,
            mode="markers",
            marker=dict(symbol="triangle-down", size=13, color="#1db954"),
            name="卖出信号",
        ), row=1, col=1)

    vol_colors = ["#e33e3e" if c >= o else "#1db954"
                  for c, o in zip(df["Close"], df["Open"])]
    fig.add_trace(go.Bar(x=df.index, y=df["Volume"],
        marker_color=vol_colors, name="成交量", showlegend=False), row=2, col=1)

    fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["rsi14"],
        line=dict(color="#f39c12", width=1.5), name="RSI"), row=3, col=1)
    fig.add_hline(y=70, line=dict(color="red",   dash="dash", width=1), row=3, col=1)
    fig.add_hline(y=30, line=dict(color="green", dash="dash", width=1), row=3, col=1)

    fig.update_layout(
        height=700, template="plotly_dark",
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", y=1.02),
        margin=dict(l=0, r=0, t=30, b=0),
    )
    st.plotly_chart(fig, use_container_width=True)

# ── TAB2: 权益曲线 ──────────────────────────────────────────
with tab2:
    bh_curve = df["Close"] / df["Close"].iloc[0] * capital
    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(
        x=eq.index, y=eq.values,
        fill="tozeroy", fillcolor="rgba(0,212,170,0.10)",
        line=dict(color="#00d4aa", width=2.5),
        name=f"策略 ({ann:.1f}%/年)",
    ))
    fig2.add_trace(go.Scatter(
        x=bh_curve.index, y=bh_curve.values,
        line=dict(color="#9b59b6", width=1.8, dash="dash"),
        name="买持对比",
    ))
    fig2.add_hline(y=capital,     line=dict(color="gray",    dash="dot",  width=1))
    fig2.add_hline(y=capital * 2, line=dict(color="#ffd700", dash="dash", width=1.5),
                   annotation_text="翻倍目标", annotation_position="right")
    if not trades_df.empty:
        fig2.add_trace(go.Scatter(
            x=trades_df["buy_date"],
            y=[eq.get(d, eq.iloc[0]) for d in trades_df["buy_date"]],
            mode="markers",
            marker=dict(symbol="triangle-up", size=10, color="#e33e3e"),
            name="买入点",
        ))
        fig2.add_trace(go.Scatter(
            x=trades_df["sell_date"],
            y=[eq.get(d, eq.iloc[-1]) for d in trades_df["sell_date"]],
            mode="markers",
            marker=dict(symbol="triangle-down", size=10, color="#1db954"),
            name="卖出点",
        ))
    fig2.update_layout(
        height=460, template="plotly_dark",
        xaxis_title="日期", yaxis_title="账户净值 (¥)",
        legend=dict(orientation="h", y=1.02),
        margin=dict(l=0, r=0, t=10, b=0),
    )
    st.plotly_chart(fig2, use_container_width=True)

    rolling_max = eq.cummax()
    drawdown    = (eq - rolling_max) / rolling_max * 100
    fig_dd = go.Figure(go.Scatter(
        x=drawdown.index, y=drawdown.values,
        fill="tozeroy", fillcolor="rgba(255,76,106,0.2)",
        line=dict(color="#ff4c6a", width=1.5), name="回撤",
    ))
    fig_dd.update_layout(height=200, template="plotly_dark",
        title="回撤曲线", yaxis_title="回撤 (%)",
        margin=dict(l=0, r=0, t=30, b=0))
    st.plotly_chart(fig_dd, use_container_width=True)

# ── TAB3: 交易明细 ──────────────────────────────────────────
with tab3:
    if trades_df.empty:
        st.info("暂无交易记录，尝试缩短持仓天数或选择趋势更强的标的。")
    else:
        fig3 = go.Figure(go.Bar(
            x=list(range(1, len(trades_df)+1)),
            y=trades_df["pnl"],
            marker_color=["#e33e3e" if v >= 0 else "#1db954" for v in trades_df["pnl"]],
            text=[f"{'+'if v>=0 else ''}{v:,.0f}" for v in trades_df["pnl"]],
            textposition="outside", name="每笔盈亏",
        ))
        fig3.update_layout(height=300, template="plotly_dark",
            title="每笔交易盈亏 (¥)", xaxis_title="第N笔", yaxis_title="盈亏",
            margin=dict(l=0, r=0, t=40, b=0))
        st.plotly_chart(fig3, use_container_width=True)

        fig4 = px.histogram(trades_df, x="return_pct", nbins=20,
            color_discrete_sequence=["#00d4aa"],
            title="单笔收益率分布 (%)", template="plotly_dark")
        fig4.add_vline(x=0, line=dict(color="white", dash="dash"))
        fig4.update_layout(height=240, margin=dict(l=0, r=0, t=40, b=0))
        st.plotly_chart(fig4, use_container_width=True)

        st.subheader(f"交易明细  {display_name}  (共 {len(trades_df)} 笔)")
        disp = trades_df.copy()
        disp.insert(0, "股票代码", symbol)
        disp.insert(1, "股票名称", display_name)
        disp["buy_date"]  = disp["buy_date"].astype(str).str[:10]
        disp["sell_date"] = disp["sell_date"].astype(str).str[:10]
        disp["盈亏(¥)"] = disp["pnl"].apply(lambda x: f"{'+'if x>=0 else ''}{x:,.2f}")
        disp["收益率"]  = disp["return_pct"].apply(lambda x: f"{'+'if x>=0 else ''}{x:.2f}%")
        disp = disp.rename(columns={
            "buy_date": "买入日期", "sell_date": "卖出日期",
            "buy_price": "买入价", "sell_price": "卖出价",
            "shares": "股数",
        })
        cols = ["股票代码", "股票名称", "买入日期", "卖出日期",
                "买入价", "卖出价", "股数", "盈亏(¥)", "收益率"]
        if "hold_days" in disp.columns:
            disp = disp.rename(columns={"hold_days": "持仓天数"})
            cols.append("持仓天数")
        st.dataframe(disp[cols], use_container_width=True, height=380)

# ── TAB4: 多标的扫描 ────────────────────────────────────────
with tab4:
    scan_list = [s.strip() for s in scan_symbols_input.splitlines()
                 if s.strip().isdigit() and len(s.strip()) == 6]

    if st.button("🚀 开始扫描", type="primary"):
        prog  = st.progress(0, text="扫描中...")
        rows  = []
        for i, sym in enumerate(scan_list):
            try:
                dfs  = load_data(sym, days_back)
                if dfs.empty or len(dfs) < 62:
                    continue
                ress  = run_backtest(dfs, initial_capital=capital,
                                     commission=commission, hold_days=hold_days)
                sig   = get_today_signal(dfs)
                sname = load_stock_name(sym)
                bh    = (dfs["Close"].iloc[-1] / dfs["Close"].iloc[0] - 1) * 100
                _, sc, _ = calc_conditions(dfs)
                rows.append({
                    "代码":     sym,
                    "名称":     sname,
                    "今日信号": {"BUY":"🟢 买入","SELL":"🔴 卖出","HOLD":"🟡 观望"}[sig],
                    "条件分":   f"{sc}/7",
                    "年化收益%": round(ress["annual_return"], 1),
                    "总收益%":   round(ress["total_return"], 1),
                    "最大回撤%": round(ress["max_drawdown"], 1),
                    "胜率%":     round(ress["win_rate"], 1),
                    "夏普":      round(ress["sharpe"], 2),
                    "交易数":    ress["num_trades"],
                    "结论": ("🏆 翻倍" if ress["annual_return"] >= 100
                             else ("🎯 高收益" if ress["annual_return"] >= 50 else "")),
                })
            except Exception as e:
                rows.append({"代码": sym, "名称": "ERROR", "今日信号": str(e),
                             "条件分": "-", "年化收益%": 0, "总收益%": 0,
                             "最大回撤%": 0, "胜率%": 0, "夏普": 0,
                             "交易数": 0, "结论": "❌"})
            prog.progress((i+1)/len(scan_list),
                          text=f"已扫描 {i+1}/{len(scan_list)}：{sym}")

        prog.empty()
        if rows:
            scan_df = pd.DataFrame(rows).sort_values("年化收益%", ascending=False)
            fig5 = px.bar(
                scan_df, x="年化收益%", y="名称", orientation="h",
                color="年化收益%",
                color_continuous_scale=["#1db954", "#ffd700", "#e33e3e"],
                text="年化收益%", template="plotly_dark",
                title="各标的年化收益率对比",
            )
            fig5.add_vline(x=100, line=dict(color="#ffd700", dash="dash"),
                           annotation_text="翻倍线")
            fig5.update_layout(height=max(300, len(rows)*45),
                               coloraxis_showscale=False,
                               margin=dict(l=0, r=0, t=40, b=0))
            st.plotly_chart(fig5, use_container_width=True)
            st.dataframe(scan_df.set_index("代码"), use_container_width=True,
                         height=400)
    else:
        st.info(f"侧边栏已配置 {len(scan_list)} 个标的，点击「开始扫描」运行。")
