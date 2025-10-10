from __future__ import annotations
import logging
import os
import requests
import feedparser
import re
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from dataclasses import dataclass
from urllib.parse import urljoin, quote

logger = logging.getLogger(__name__)

# Check for proxy configuration
proxy_url = os.getenv('PROXY_URL')
if proxy_url:
    logger.info(f"Using proxy: {proxy_url}")
    PROXIES = {'http': proxy_url, 'https': proxy_url}
else:
    PROXIES = None

# RSS Feed Sources for Financial News
RSS_SOURCES = {
    'marketwatch_topstories': {
        'url': 'http://feeds.marketwatch.com/marketwatch/topstories/',
        'name': 'MarketWatch Top Stories'
    },
    'marketwatch_realtimeheadlines': {
        'url': 'http://feeds.marketwatch.com/marketwatch/realtimeheadlines/',
        'name': 'MarketWatch Real-time'
    },
    'forbes_business': {
        'url': 'https://www.forbes.com/business/feed/',
        'name': 'Forbes Business'
    },
    'cnn_business': {
        'url': 'http://rss.cnn.com/rss/money_latest.rss',
        'name': 'CNN Business'
    },
    'yahoo_finance_news': {
        'url': 'https://finance.yahoo.com/news/rssindex',
        'name': 'Yahoo Finance News'
    }
}


@dataclass
class NewsItem:
    """新闻项目数据结构"""

    title: str
    content: str
    url: str
    published_at: str
    source: str
    symbol: Optional[str] = None


def fetch_stocks_news(symbols: List[str], limit: int = 5) -> Dict[str, List[NewsItem]]:
    """
    获取股票相关新闻

    Args:
        symbols: 股票代码列表 (如 ['AAPL', 'GOOGL'])
        limit: 每只股票获取的新闻数量限制

    Returns:
        Dict[str, List[NewsItem]]: 按股票分组的新闻列表
    """
    news_by_symbol = {}

    for symbol in symbols:
        try:
            # 获取股票基础名称
            base_symbol = symbol
            news_items = _fetch_news_for_symbol(base_symbol, limit)
            news_by_symbol[symbol] = news_items
            logger.info(f"获取到 {len(news_items)} 条 {symbol} 相关新闻")
        except Exception as e:
            logger.error(f"获取 {symbol} 新闻失败: {e}")
            news_by_symbol[symbol] = []

    return news_by_symbol


def _fetch_news_for_symbol(symbol: str, limit: int) -> List[NewsItem]:
    """
    为单个股票获取新闻
    获取通用财经新闻，让LLM来判断相关性
    """
    all_news_items = []

    # 从所有RSS源获取新闻
    for source_key, source_config in RSS_SOURCES.items():
        try:
            source_news = _fetch_from_rss_feed(source_config, symbol)
            all_news_items.extend(source_news)
            logger.debug(f"从 {source_config['name']} 获取到 {len(source_news)} 条新闻")
        except Exception as e:
            logger.error(f"从 {source_config['name']} 获取新闻失败: {e}")
            continue

    # 按发布时间排序，取最新的
    all_news_items.sort(key=lambda x: x.published_at, reverse=True)
    
    # 去重 - 基于标题相似性
    unique_news = _deduplicate_news(all_news_items)
    
    return unique_news[:limit]


def _fetch_from_rss_feed(source_config: Dict, symbol: str) -> List[NewsItem]:
    """从RSS源获取新闻"""
    news_items = []
    
    try:
        # 配置feedparser的用户代理和超时
        import socket
        socket.setdefaulttimeout(30)
        
        # 使用feedparser解析RSS，添加用户代理
        feedparser.USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        
        feed = feedparser.parse(source_config['url'])
        
        if feed.bozo and feed.bozo_exception:
            logger.debug(f"RSS解析警告 {source_config['name']}: {feed.bozo_exception}")
            # 如果有严重错误，跳过这个源
            if "URLError" in str(feed.bozo_exception) or "SSL" in str(feed.bozo_exception):
                logger.warning(f"跳过 {source_config['name']} 由于网络错误: {feed.bozo_exception}")
                return news_items
        
        logger.debug(f"从 {source_config['name']} 获取到 {len(feed.entries)} 条RSS条目")
        
        # 遍历RSS条目，获取所有财经新闻
        for entry in feed.entries:
            title = getattr(entry, 'title', '')
            summary = getattr(entry, 'summary', '')
            description = getattr(entry, 'description', '')
            
            # 解析发布时间
            published_time = _parse_published_time(entry)
            
            # 获取链接
            link = getattr(entry, 'link', '')
            
            # 获取内容
            content = summary or description or title
            
            news_item = NewsItem(
                title=title,
                content=_clean_html_content(content),
                url=link,
                published_at=published_time,
                source=source_config['name'],
                symbol=symbol  # 保留symbol用于追踪，但不用于过滤
            )
            
            news_items.append(news_item)
                
    except Exception as e:
        logger.error(f"从RSS源 {source_config['name']} 获取新闻失败: {e}")
    
    return news_items


def _parse_published_time(entry) -> str:
    """解析RSS条目的发布时间"""
    try:
        # 尝试不同的时间字段
        time_fields = ['published_parsed', 'updated_parsed']
        
        for field in time_fields:
            if hasattr(entry, field) and getattr(entry, field):
                time_struct = getattr(entry, field)
                return datetime(*time_struct[:6]).isoformat()
        
        # 尝试字符串字段
        string_fields = ['published', 'updated']
        for field in string_fields:
            if hasattr(entry, field) and getattr(entry, field):
                # 使用feedparser的内置时间解析
                try:
                    import time
                    time_struct = time.strptime(getattr(entry, field), '%a, %d %b %Y %H:%M:%S %Z')
                    return datetime(*time_struct[:6]).isoformat()
                except:
                    continue
                    
    except Exception as e:
        logger.debug(f"解析时间失败: {e}")
    
    # 默认使用当前时间
    return datetime.now().isoformat()


def _clean_html_content(content: str) -> str:
    """清理HTML标签和多余空白"""
    if not content:
        return ""
    
    # 移除HTML标签
    clean_content = re.sub(r'<[^>]+>', '', content)
    
    # 清理多余的空白字符
    clean_content = re.sub(r'\s+', ' ', clean_content).strip()
    
    # 限制长度
    if len(clean_content) > 500:
        clean_content = clean_content[:497] + "..."
    
    return clean_content


def _deduplicate_news(news_items: List[NewsItem]) -> List[NewsItem]:
    """基于标题相似性去重新闻"""
    if not news_items:
        return []
    
    unique_news = []
    seen_titles = set()
    
    for item in news_items:
        # 简化标题用于比较（移除标点符号，转为小写）
        normalized_title = re.sub(r'[^\w\s]', '', item.title.lower()).strip()
        
        # 检查是否已存在相似标题
        is_duplicate = False
        for seen_title in seen_titles:
            # 计算相似度（简单的词汇重叠检查）
            words1 = set(normalized_title.split())
            words2 = set(seen_title.split())
            
            if len(words1) > 0 and len(words2) > 0:
                overlap = len(words1.intersection(words2))
                similarity = overlap / min(len(words1), len(words2))
                
                if similarity > 0.7:  # 70%相似度阈值
                    is_duplicate = True
                    break
        
        if not is_duplicate:
            unique_news.append(item)
            seen_titles.add(normalized_title)
    
    return unique_news
