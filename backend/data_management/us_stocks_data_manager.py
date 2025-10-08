from __future__ import annotations
import logging
import pandas as pd
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional
from sqlmodel import Session, select

from models import StockSymbol, DailyMarketData, engine
from market_data.yahoo_finance import fetch_us_stocks_symbols, fetch_stock_history

logger = logging.getLogger(__name__)

def save_stock_symbols_to_db() -> int:
    """保存股票列表到数据库"""
    logger.info("Saving stock symbols to database...")
    
    try:
        # 获取股票数据
        stocks_df = fetch_us_stocks_symbols()
        
        if stocks_df.empty:
            logger.warning("No stock data available to save")
            return 0
        
        saved_count = 0
        with Session(engine) as session:
            for _, row in stocks_df.iterrows():
                # 检查是否已存在
                existing = session.exec(
                    select(StockSymbol).where(StockSymbol.symbol == row['symbol'])
                ).first()
                
                if existing:
                    # 更新现有记录
                    existing.name = row['name']
                    existing.sector = row['sector']
                    existing.industry = row['industry']
                    existing.market_cap = row['marketCap']
                    existing.exchange = row['exchange']
                    existing.currency = row['currency']
                    existing.updated_at = datetime.now()
                else:
                    # 创建新记录
                    stock = StockSymbol(
                        symbol=row['symbol'],
                        name=row['name'],
                        sector=row['sector'],
                        industry=row['industry'],
                        market_cap=row['marketCap'],
                        exchange=row['exchange'],
                        currency=row['currency']
                    )
                    session.add(stock)
                
                saved_count += 1
            
            session.commit()
        
        logger.info(f"Successfully saved {saved_count} stock symbols to database")
        return saved_count
        
    except Exception as e:
        logger.error(f"Failed to save stock symbols to database: {e}")
        return 0

def save_daily_market_data(
    symbol: str,
    market_data: pd.DataFrame
) -> int:
    """保存单只股票的日行情数据到数据库"""
    try:
        if market_data.empty:
            logger.warning(f"No market data available for {symbol}")
            return 0
        
        saved_count = 0
        with Session(engine) as session:
            for _, row in market_data.iterrows():
                # 检查是否已存在
                existing = session.exec(
                    select(DailyMarketData).where(
                        DailyMarketData.symbol == symbol,
                        DailyMarketData.date == row['date']
                    )
                ).first()
                
                if existing:
                    # 更新现有记录
                    existing.open_price = row['open']
                    existing.high_price = row['high']
                    existing.low_price = row['low']
                    existing.close_price = row['close']
                    existing.volume = row['volume']
                    existing.change_pct = row['change_pct']
                else:
                    # 创建新记录
                    daily_data = DailyMarketData(
                        symbol=symbol,
                        date=row['date'],
                        open_price=row['open'],
                        high_price=row['high'],
                        low_price=row['low'],
                        close_price=row['close'],
                        volume=row['volume'],
                        change_pct=row['change_pct']
                    )
                    session.add(daily_data)
                
                saved_count += 1
            
            session.commit()
        
        logger.info(f"Successfully saved {saved_count} daily records for {symbol}")
        return saved_count
        
    except Exception as e:
        logger.error(f"Failed to save daily market data for {symbol}: {e}")
        return 0

def get_stock_symbols_from_db() -> pd.DataFrame:
    """从数据库获取股票列表"""
    try:
        with Session(engine) as session:
            statement = select(StockSymbol)
            symbols = session.exec(statement).all()
            
            if not symbols:
                return pd.DataFrame()
            
            data = [
                {
                    'symbol': s.symbol,
                    'name': s.name,
                    'sector': s.sector,
                    'industry': s.industry,
                    'marketCap': s.market_cap,
                    'exchange': s.exchange,
                    'currency': s.currency
                }
                for s in symbols
            ]
            
            return pd.DataFrame(data)
            
    except Exception as e:
        logger.error(f"Failed to get stock symbols from database: {e}")
        return pd.DataFrame()

def get_stock_history_from_db(
    symbol: str,
    start_date: date,
    end_date: date
) -> pd.DataFrame:
    """从数据库获取单只股票的历史数据"""
    try:
        with Session(engine) as session:
            statement = select(DailyMarketData).where(
                DailyMarketData.symbol == symbol,
                DailyMarketData.date >= start_date,
                DailyMarketData.date <= end_date
            ).order_by(DailyMarketData.date)
            
            records = session.exec(statement).all()
            
            if not records:
                return pd.DataFrame()
            
            data = [
                {
                    'date': r.date,
                    'open': r.open_price,
                    'high': r.high_price,
                    'low': r.low_price,
                    'close': r.close_price,
                    'volume': r.volume,
                    'change_pct': r.change_pct,
                    'symbol': r.symbol
                }
                for r in records
            ]
            
            return pd.DataFrame(data)
            
    except Exception as e:
        logger.error(f"Failed to get stock history from database for {symbol}: {e}")
        return pd.DataFrame()

def update_stock_data(top_n: int = 50) -> Dict[str, int]:
    """更新股票数据和行情数据"""
    logger.info(f"Updating stock data for top {top_n} stocks...")
    
    result = {
        'symbols_saved': 0,
        'market_data_saved': 0,
        'stocks_processed': 0
    }
    
    try:
        # 1. 更新股票列表
        result['symbols_saved'] = save_stock_symbols_to_db()
        
        # 2. 获取需要更新的股票列表
        stocks_df = get_stock_symbols_from_db()
        if not stocks_df.empty:
            # 按市值排序获取前N个
            stocks_df = stocks_df.sort_values('marketCap', ascending=False).head(top_n)
            symbols = stocks_df['symbol'].tolist()
            
            # 3. 更新每只股票的历史数据
            end_date = date.today()
            start_date = end_date - timedelta(days=365)  # 过去一年的数据
            
            for symbol in symbols:
                try:
                    # 从Yahoo Finance获取数据
                    market_data = fetch_stock_history(symbol, start_date, end_date)
                    
                    if not market_data.empty:
                        # 保存到数据库
                        saved_count = save_daily_market_data(symbol, market_data)
                        result['market_data_saved'] += saved_count
                        result['stocks_processed'] += 1
                        
                except Exception as e:
                    logger.error(f"Failed to update data for {symbol}: {e}")
        
        logger.info(f"Stock data update completed: {result}")
        
    except Exception as e:
        logger.error(f"Failed to update stock data: {e}")
    
    return result