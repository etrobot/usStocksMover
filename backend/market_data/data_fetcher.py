from __future__ import annotations
import logging
from datetime import date, timedelta
from typing import Dict, List, Optional

import pandas as pd
from utils import update_task_progress
from .yahoo_finance import fetch_us_stocks_symbols, fetch_multiple_stocks_history

logger = logging.getLogger(__name__)


def fetch_top_symbols(top_n: int) -> pd.DataFrame:
    """Fetch all available US stocks symbols"""
    logger.info("Fetching all US stocks symbols...")
    try:
        df = fetch_us_stocks_symbols()[:top_n]
        logger.info(f"Successfully fetched {len(df)} US stocks symbols")
        return df
    except Exception as e:
        logger.error(f"Failed to fetch stock symbols: {e}")
        return pd.DataFrame()  # Return empty DataFrame instead of failing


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



