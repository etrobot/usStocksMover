from __future__ import annotations
import logging
from datetime import date, timedelta
from typing import Dict, List, Optional

import pandas as pd
from utils import update_task_progress
from .yahoo_finance import fetch_us_stocks_symbols, fetch_top_stocks_by_market_cap, fetch_multiple_stocks_history

logger = logging.getLogger(__name__)


def fetch_symbols() -> pd.DataFrame:
    """Fetch all available US stocks symbols"""
    logger.info("Fetching all US stocks symbols...")
    df = fetch_us_stocks_symbols()
    logger.info(f"Successfully fetched {len(df)} US stocks symbols")
    return df


def fetch_top_symbols_by_market_cap(top_n: int = 50) -> pd.DataFrame:
    """获取按市值排序的前N个股票"""
    logger.info(f"Fetching top {top_n} stocks by market cap...")
    df = fetch_top_stocks_by_market_cap(top_n)
    logger.info(f"Successfully fetched top {len(df)} stocks by market cap")
    return df


def fetch_top_symbols_by_turnover(top_n: int = 50) -> pd.DataFrame:
    """获取按成交量排序的前N个股票"""
    logger.info(f"Fetching top {top_n} stocks by turnover...")
    
    try:
        # 先获取所有可用的股票数据
        all_stocks = fetch_us_stocks_symbols()
        
        if all_stocks.empty:
            logger.warning("No stock data available, returning empty DataFrame")
            return pd.DataFrame()
        
        # 按成交量（volume）降序排序，获取前N个
        top_stocks = all_stocks.sort_values('volume', ascending=False).head(top_n)
        
        logger.info(f"Successfully fetched top {len(top_stocks)} stocks by turnover")
        return top_stocks
        
    except Exception as e:
        logger.error(f"Failed to fetch top stocks by turnover: {e}")
        return pd.DataFrame()


def fetch_history(
    symbols: List[str],
    start_date: date,
    end_date: date,
    task_id: Optional[str] = None,
    interval: str = "1d",
) -> Dict[str, pd.DataFrame]:
    """Fetch historical price data for multiple stocks"""
    logger.info(f"Fetching historical data for {len(symbols)} stocks from {start_date} to {end_date}")
    
    history = fetch_multiple_stocks_history(symbols, start_date, end_date, task_id, interval)
    
    logger.info(f"Successfully fetched historical data for {len(history)}/{len(symbols)} stocks")
    return history



