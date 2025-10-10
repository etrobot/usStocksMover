from __future__ import annotations
import logging
import pandas as pd
import requests
import json
import time
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

def fetch_us_stocks_symbols() -> pd.DataFrame:
    """获取当前最活跃的美股 - 使用直接API调用彻底避免akshare和yfinance"""
    logger.info("Fetching real-time US stocks data using direct API (no akshare/yfinance)...")
    

    # 使用您提供的API端点
    url = "https://push2.eastmoney.com/api/qt/clist/get"
    
    # 参数设置 - 使用您提供的参数
    params = {
        'np': '1',
        'fltt': '1',
        'invt': '2',
        'fs': 'm:105,m:106,m:107',  # 美股市场
        'fields': 'f12,f13,f14,f1,f2,f4,f3,f152,f17,f28,f15,f16,f18,f20,f115',
        'fid': 'f3',
        'pn': '1',
        'pz': '100',  # 获取更多数据
        'po': '1',
        'dect': '1',
        'ut': 'fa5fd1943c7b386f172d6893dbfba10b',
        'wbp2u': '|0|0|0|web',
        '_': str(int(time.time() * 1000))
    }
    
    # 设置请求头
    headers = {
        'Accept': '*/*',
        'Accept-Language': 'zh-CN,zh-TW;q=0.9,zh;q=0.8,en-US;q=0.7,en;q=0.6,ja;q=0.5',
        'Connection': 'keep-alive',
        'Referer': 'https://quote.eastmoney.com/center/gridlist.html',
        'Sec-Fetch-Dest': 'script',
        'Sec-Fetch-Mode': 'no-cors',
        'Sec-Fetch-Site': 'same-site',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36',
        'sec-ch-ua': '"Chromium";v="140", "Not=A?Brand";v="24", "Google Chrome";v="140"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"macOS"'
    }
    
    response = requests.get(url, params=params, headers=headers, timeout=30)
    

    content = response.text

    data = json.loads(content)
    print(data)

    
    if data.get('data') and 'diff' in data['data']:
        stocks = data['data']['diff']
        
        # 转换为DataFrame
        stock_data = []
        
        # 列映射（根据您提供的映射）
        column_mapping = {
            'f12': '代码',
            'f13': '市场',
            'f14': '名称',
            'f1': '预期值',
            'f2': '最新价',
            'f4': '涨跌额',
            'f3': '涨跌幅',
            'f152': '市盈率TTM',
            'f17': '成交量',
            'f20': '成交额',
            'f15': '最高',
            'f18': '昨收',
            'f16': '最低',
            'f28': '今开'
        }
        
        # 修复：stocks是一个列表，不是字典
        for stock_info in stocks:
            # 提取股票信息
            stock_dict = {}
            for key, chinese_name in column_mapping.items():
                stock_dict[chinese_name] = stock_info.get(key, 0)
            
            # 计算市值（如果可用）
            symbol = stock_dict.get('代码', '')
            if symbol and isinstance(symbol, str) and symbol.isupper():
                stock_data.append(stock_dict)
        
        if stock_data:
            us_stock_data = pd.DataFrame(stock_data)
            
            # 重命名列以匹配我们的数据结构
            us_stock_data = us_stock_data.rename(columns={
                '代码': 'symbol',
                '名称': 'name',
                '最新价': 'currentPrice',
                '成交量': 'volume',
                '成交额': 'turnover',
                '涨跌幅': 'change_pct',
                '涨跌额': 'change_amount',
                '昨收': 'previousClose',
                '今开': 'open',
                '最高': 'high',
                '最低': 'low'
            })
            
            # 转换数值格式 - EastMoney API 返回的是放大了100倍的数值
            if 'currentPrice' in us_stock_data.columns:
                us_stock_data['currentPrice'] = us_stock_data['currentPrice'] / 100.0
            if 'change_pct' in us_stock_data.columns:
                us_stock_data['change_pct'] = us_stock_data['change_pct'] / 100.0
            if 'open' in us_stock_data.columns:
                us_stock_data['open'] = us_stock_data['open'] / 100.0
            if 'high' in us_stock_data.columns:
                us_stock_data['high'] = us_stock_data['high'] / 100.0
            if 'low' in us_stock_data.columns:
                us_stock_data['low'] = us_stock_data['low'] / 100.0
            if 'previousClose' in us_stock_data.columns:
                us_stock_data['previousClose'] = us_stock_data['previousClose'] / 100.0
            

            # 选择需要的列
            columns_required = ['symbol', 'name', 'currentPrice', 'change_pct']
            
            # 确保所有需要的列都存在
            for col in columns_required:
                if col not in us_stock_data.columns:
                    us_stock_data[col] = '' if col in ['symbol', 'name'] else 0
            
            result_df = us_stock_data[columns_required]
            
            logger.info(f"Successfully fetched real-time data for {len(result_df)} US stocks using direct API (no akshare/yfinance)")

            return result_df
    
    logger.error("Direct API call failed, providing fallback data")
        


def fetch_stock_history(
    symbol: str,
    start_date: date,
    end_date: date,
    interval: str = "1d"
) -> pd.DataFrame:
    """获取单只股票的历史数据 - 使用akshare作为备用方案"""
    logger.info(f"Fetching historical data for {symbol} from {start_date} to {end_date}")
    
    try:
        # 尝试使用yfinance作为主要数据源
        try:
            import yfinance as yf
            logger.info("Trying yfinance for historical data")
            
            ticker = yf.Ticker(symbol)
            df_yf = ticker.history(start=start_date, end=end_date, interval=interval)
            
            if df_yf is not None and not df_yf.empty:
                # 重置索引以获得日期列
                df_yf = df_yf.reset_index()
                
                # 重命名列以匹配现有格式
                df_yf = df_yf.rename(columns={
                    'Date': 'date',
                    'Open': 'open',
                    'High': 'high',
                    'Low': 'low',
                    'Close': 'close',
                    'Volume': 'volume'
                })
                
                # 添加股票代码
                df_yf['symbol'] = symbol
                
                # 计算涨跌幅
                df_yf['change_pct'] = (df_yf['close'].pct_change() * 100).fillna(0)
                
                # 格式化日期
                df_yf['date'] = pd.to_datetime(df_yf['date']).dt.date
                
                # 重新排列列顺序
                df_yf = df_yf[['symbol', 'date', 'open', 'high', 'low', 'close', 'volume', 'change_pct']]
                
                logger.info(f"Successfully fetched {len(df_yf)} records for {symbol} using yfinance")
                return df_yf
                
        except Exception as yf_error:
            logger.warning(f"yfinance failed for {symbol}: {yf_error}")
        
        # 尝试使用akshare作为备用方案（已知有问题但保留尝试）
        try:
            import akshare as ak
            logger.info("Trying akshare for historical data")
            
            start_str_ak = start_date.strftime("%Y%m%d")
            end_str_ak = end_date.strftime("%Y%m%d")
            
            # 添加更多的错误处理
            df_ak = None
            try:
                df_ak = ak.stock_us_hist(symbol=symbol, period="daily", start_date=start_str_ak, end_date=end_str_ak, adjust="")
            except (TypeError, KeyError, AttributeError) as ak_api_error:
                logger.warning(f"akshare API internal error for {symbol}: {ak_api_error}")
                df_ak = None
            
            if df_ak is not None and not df_ak.empty:
                # 重命名列以匹配现有格式
                df_ak = df_ak.rename(columns={
                    '日期': 'date',
                    '开盘': 'open',
                    '最高': 'high',
                    '最低': 'low',
                    '收盘': 'close',
                    '成交量': 'volume'
                })
                
                # 添加股票代码
                df_ak['symbol'] = symbol
                
                # 计算涨跌幅
                df_ak['change_pct'] = (df_ak['close'].pct_change() * 100).fillna(0)
                
                # 格式化日期
                df_ak['date'] = pd.to_datetime(df_ak['date']).dt.date
                
                # 重新排列列顺序
                df_ak = df_ak[['symbol', 'date', 'open', 'high', 'low', 'close', 'volume', 'change_pct']]
                
                logger.info(f"Successfully fetched {len(df_ak)} records for {symbol} using akshare")
                return df_ak
            
        except Exception as ak_error:
            logger.warning(f"akshare fallback failed for {symbol}: {ak_error}")
        
        # 如果akshare失败，返回空DataFrame
        logger.warning(f"No historical data available for {symbol}")
        return pd.DataFrame()
        
    except Exception as e:
        logger.error(f"Exception in fetch_stock_history for {symbol}: {e}")
        return pd.DataFrame()

def fetch_multiple_stocks_history(
    symbols: List[str],
    start_date: date,
    end_date: date,
    task_id: Optional[str] = None,
    interval: str = "1d"
) -> Dict[str, pd.DataFrame]:
    """批量获取多只股票的历史数据"""
    import time
    
    history: Dict[str, pd.DataFrame] = {}
    logger.info(f"Fetching historical data for {len(symbols)} stocks from {start_date} to {end_date}")
    
    for i, symbol in enumerate(symbols):
        if task_id:
            from utils import update_task_progress
            progress = 0.2 + (0.5 * i / len(symbols))
            update_task_progress(task_id, progress, f"获取历史数据 {i+1}/{len(symbols)}: {symbol}")
        
        try:
            df = fetch_stock_history(symbol, start_date, end_date, interval)
            if not df.empty:
                history[symbol] = df
                
        except Exception as e:
            logger.error(f"Failed to fetch data for {symbol}: {e}")
        
        # 简单的延迟控制避免API限制
        if i < len(symbols) - 1:
            time.sleep(0.1)
    
    logger.info(f"Successfully fetched historical data for {len(history)}/{len(symbols)} stocks")
    return history


