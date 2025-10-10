from __future__ import annotations
import logging
import pandas as pd
import numpy as np
from datetime import date, datetime, timedelta
from typing import List, Dict, Any, Optional
import threading

from models import TaskStatus
from utils import update_task_progress, TASKS
from market_data.data_fetcher import fetch_top_symbols, fetch_history
from factors import list_factors, run_factor_calculations
from data_management.us_stocks_data_manager import update_stock_data

logger = logging.getLogger(__name__)

def run_analysis_task(
    task_id: str,
    top_n: int,
    selected_factors: Optional[List[str]] = None,
    collect_latest_data: bool = True,
    stop_event: Optional[threading.Event] = None,
):
    """运行股票分析任务"""
    logger.info(f"🚀 启动股票分析任务: {task_id}")
    logger.info(f"📋 任务参数: top_n={top_n}, selected_factors={selected_factors}, collect_latest_data={collect_latest_data}")
    
    if stop_event and stop_event.is_set():
        logger.info(f"⏹️ 任务 {task_id} 在启动前就被停止")
        return
    
    try:
        # 更新任务状态
        update_task_progress(task_id, 0.05, "正在获取股票列表...")
        
        # 1. 获取按涨幅排序的前N个股票
        stocks_df = fetch_top_symbols(top_n)
        
        if stop_event and stop_event.is_set():
            logger.info(f"Task {task_id} stopped during stock list fetch")
            return
        
        if stocks_df.empty:
            error_msg = "无法获取股票数据，请检查网络连接"
            update_task_progress(task_id, 1.0, error_msg)
            TASKS[task_id].status = TaskStatus.FAILED
            logger.error(f"Task {task_id} failed: {error_msg}")
            return
        
        symbols = stocks_df['symbol'].tolist()
        logger.info(f"Retrieved {len(symbols)} symbols for analysis")
        
        # 2. 如果需要，收集最新数据
        if collect_latest_data:
            update_task_progress(task_id, 0.1, "正在更新股票数据...")
            
            try:
                update_result = update_stock_data(top_n)
                logger.info(f"Stock data update result: {update_result}")
            except Exception as e:
                logger.warning(f"Failed to update stock data: {e}")
                # 继续执行，使用已有的数据
        
        if stop_event and stop_event.is_set():
            logger.info(f"Task {task_id} stopped during data update")
            return
        
        # 3. 获取历史数据
        update_task_progress(task_id, 0.2, "正在获取历史数据...")
        
        end_date = date.today()
        start_date = end_date - timedelta(days=365)  # 过去一年的数据
        
        history = fetch_history(symbols, start_date, end_date, task_id=task_id)
        
        if stop_event and stop_event.is_set():
            logger.info(f"Task {task_id} stopped during history fetch")
            return
        
        if not history:
            error_msg = "无法获取历史数据，请检查网络连接"
            update_task_progress(task_id, 1.0, error_msg)
            TASKS[task_id].status = TaskStatus.FAILED
            logger.error(f"Task {task_id} failed: {error_msg}")
            return
        
        # 4. 获取当日热门股票数据（用于成交额排序）
        update_task_progress(task_id, 0.6, "正在分析市场数据...")
        
        top_spot = stocks_df  # 使用市值排序的股票
        
        # 5. 运行因子计算
        update_task_progress(task_id, 0.7, "正在计算技术指标...")
        
        factor_results = run_factor_calculations(
            history, top_spot, selected_factors, task_id=task_id
        )
        
        if stop_event and stop_event.is_set():
            logger.info(f"Task {task_id} stopped during factor calculations")
            return
        
        # 6. 整合结果
        update_task_progress(task_id, 0.9, "正在生成分析报告...")
        
        # 检查 factor_results 是否有 symbol 列，如果有，设置为索引
        if hasattr(factor_results, 'columns') and 'symbol' in factor_results.columns:
            factor_results = factor_results.set_index('symbol')
        
        # 将结果转换为前端可用的格式
        result_data = []
        for symbol in symbols:
            if symbol not in factor_results.index:
                logger.debug(f"跳过符号 {symbol}: 不在 factor_results 索引中")
                continue
            
            # 获取股票基本信息
            stock_info = stocks_df[stocks_df['symbol'] == symbol].iloc[0]
            factor_row = factor_results.loc[symbol]
            
            # 构建结果项
            result_item = {
                'symbol': symbol,
                'name': stock_info.get('name', symbol),
                'turnover': stock_info.get('turnover', 0),
                'currentPrice': stock_info.get('currentPrice', 0),
                'changePct': stock_info.get('change_pct', 0),
                'ranking': 0,       # 需要根据分数排序
            }
            
            # 添加因子分数
            for factor_name in factor_results.columns:
                if factor_name not in ['symbol', 'name']:
                    result_item[f'factor_{factor_name}'] = factor_row.get(factor_name, 0)
            
            # 计算综合分数（简单平均）
            factor_scores = [
                result_item.get(f'factor_{factor_name}', 0) 
                for factor_name in factor_results.columns 
                if factor_name not in ['symbol', 'name']
            ]
            if factor_scores:
                result_item['overall_score'] = np.mean(factor_scores)
            else:
                result_item['overall_score'] = 0
            
            result_data.append(result_item)
        
        logger.info(f"成功处理 {len(result_data)} 个股票符号")
        
        # 按综合分数排序
        result_data.sort(key=lambda x: x.get('overall_score', 0), reverse=True)
        
        # 添加排名
        for i, item in enumerate(result_data):
            item['ranking'] = i + 1
        
        # 7. 保存结果到缓存
        try:
            from data_management.services import clear_analysis_cache
            clear_analysis_cache()
        except ImportError as e:
            logger.warning(f"Could not import clear_analysis_cache: {e}, continuing without cache clearing")
        
        logger.info(f"📊 构造分析结果对象...")
        result = {
            "data": result_data,
            "count": len(result_data),
            "extended": {
                "factors": selected_factors or [f.id for f in list_factors()],
                "symbols_analyzed": len(result_data),
                "analysis_date": datetime.now().isoformat(),
                "time_range": f"{start_date} to {end_date}",
            },
        }
        logger.info(f"📊 结果对象构造完成: data长度={len(result_data)}, count={result['count']}")
        
        # 8. 保存结果到 ranking.json 文件
        logger.info(f"开始保存分析结果到 ranking.json 文件...")
        logger.info(f"结果数据长度: {len(result_data)}")
        logger.info(f"任务ID: {task_id}")
        
        import json
        import os
        ranking_data = {
            "task_id": task_id,
            "completed_at": datetime.now().isoformat(),
            "count": len(result_data),
            "data": result_data
        }
        
        logger.info(f"构造的排名数据: task_id={ranking_data['task_id']}, count={ranking_data['count']}")
        
        ranking_file_path = os.path.join("data_management", "ranking.json")
        absolute_path = os.path.abspath(ranking_file_path)
        logger.info(f"目标文件路径: {absolute_path}")
        
        try:
            # 确保目录存在
            os.makedirs(os.path.dirname(absolute_path), exist_ok=True)
            logger.info(f"目录已创建或存在: {os.path.dirname(absolute_path)}")
            
            # Convert numpy types to Python native types for JSON serialization
            def convert_numpy_types(obj):
                if hasattr(obj, 'item'):  # numpy scalar
                    return obj.item()
                elif isinstance(obj, dict):
                    return {k: convert_numpy_types(v) for k, v in obj.items()}
                elif isinstance(obj, list):
                    return [convert_numpy_types(item) for item in obj]
                else:
                    return obj
            
            ranking_data_serializable = convert_numpy_types(ranking_data)
            
            with open(absolute_path, 'w', encoding='utf-8') as f:
                json.dump(ranking_data_serializable, f, ensure_ascii=False, indent=2)
            
            logger.info(f"✅ 成功保存排名数据到文件: {absolute_path}")
            
            # 验证文件是否真的被写入
            if os.path.exists(absolute_path):
                file_size = os.path.getsize(absolute_path)
                logger.info(f"✅ 文件验证成功: 大小={file_size} 字节")
            else:
                logger.error(f"❌ 文件未找到: {absolute_path}")
                
        except Exception as save_error:
            logger.error(f"❌ 保存排名数据失败: {save_error}")
            import traceback
            logger.error(f"错误详情: {traceback.format_exc()}")
        
        # 更新任务状态为完成
        logger.info(f"🎉 分析任务完成! 任务ID: {task_id}")
        update_task_progress(task_id, 1.0, "分析完成")
        TASKS[task_id].status = TaskStatus.COMPLETED
        TASKS[task_id].result = result
        logger.info(f"✅ 任务状态已更新为 COMPLETED，结果已保存到内存")
        
        logger.info(f"Stock analysis task {task_id} completed successfully")
        
    except Exception as e:
        error_msg = f"分析过程中发生错误: {str(e)}"
        logger.error(f"❌ 任务 {task_id} 执行失败: {error_msg}")
        import traceback
        logger.error(f"❌ 完整错误堆栈: {traceback.format_exc()}")
        
        # 检查是否是停止信号
        if stop_event and stop_event.is_set():
            logger.info(f"⏹️ 任务 {task_id} 被用户取消")
            update_task_progress(task_id, 1.0, "任务已取消")
            TASKS[task_id].status = TaskStatus.CANCELLED
        else:
            logger.error(f"💥 任务 {task_id} 设置为失败状态")
            update_task_progress(task_id, 1.0, error_msg)
            TASKS[task_id].status = TaskStatus.FAILED
        
        # 重新抛出异常以便外层处理
        raise

def format_analysis_results(
    factor_results: pd.DataFrame, 
    stocks_df: pd.DataFrame
) -> List[Dict[str, Any]]:
    """格式化分析结果"""
    result_data = []
    
    for symbol in factor_results.index:
        if symbol not in factor_results.index:
            continue
        
        # 获取股票基本信息
        stock_row = stocks_df[stocks_df['symbol'] == symbol]
        if stock_row.empty:
            continue
            
        stock_info = stock_row.iloc[0]
        factor_row = factor_results.loc[symbol]
        
        # 构建结果项
        result_item = {
            'symbol': symbol,
            'name': stock_info.get('name', symbol),
            'turnover': stock_info.get('turnover', 0),
            'currentPrice': stock_info.get('currentPrice', 0),
            'changePct': stock_info.get('change_pct', 0),
            'ranking': 0,
        }
        
        # 添加因子分数
        for factor_name in factor_results.columns:
            if factor_name not in ['symbol', 'name']:
                result_item[f'factor_{factor_name}'] = factor_row.get(factor_name, 0)
        
        # 计算综合分数
        factor_scores = [
            result_item.get(f'factor_{factor_name}', 0) 
            for factor_name in factor_results.columns 
            if factor_name not in ['symbol', 'name'] and pd.notna(result_item.get(f'factor_{factor_name}', 0))
        ]
        
        if factor_scores:
            result_item['overall_score'] = np.mean(factor_scores)
        else:
            result_item['overall_score'] = 0
        
        result_data.append(result_item)
    
    # 按综合分数排序
    result_data.sort(key=lambda x: x.get('overall_score', 0), reverse=True)
    
    # 添加排名
    for i, item in enumerate(result_data):
        item['ranking'] = i + 1
    
    return result_data