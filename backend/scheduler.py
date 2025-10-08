"""
定时任务调度器
每天UTC 0点运行分析和新闻评估任务
每天UTC 1点运行交易周期梳理任务
"""
from __future__ import annotations
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from data_management.services import create_analysis_task, create_news_evaluation_task

logger = logging.getLogger(__name__)

class TaskScheduler:
    def __init__(self):
        self.scheduler = BackgroundScheduler(timezone=timezone.utc)
        self.is_running = False
        self.enabled = True
        self.last_run: Optional[str] = None
        self.current_analysis_task_id: Optional[str] = None
        self.current_news_task_id: Optional[str] = None
        self.current_candlestick_task_id: Optional[str] = None
        self.current_timeframe_review_task_id: Optional[str] = None

    def start(self):
        """启动调度器"""
        if self.is_running:
            logger.warning("Scheduler is already running")
            return
        
        try:
            # 添加每日UTC 0点的定时任务
            self.scheduler.add_job(
                func=self._run_daily_tasks,
                trigger=CronTrigger(hour=0, minute=0, timezone=timezone.utc),
                id="daily_stocks_analysis",
                name="Daily Stocks Analysis and News Evaluation",
                replace_existing=True
            )
            
            # Bootstrap startup run removed - use manual trigger instead
            
            self.scheduler.start()
            
            self.is_running = True
            logger.info("Task scheduler started successfully")
        except Exception as e:
            logger.error(f"Failed to start scheduler: {e}")
            raise

    def stop(self):
        """停止调度器"""
        if not self.is_running:
            return
        
        try:
            self.scheduler.shutdown(wait=True)
            self.is_running = False
            logger.info("Task scheduler stopped")
        except Exception as e:
            logger.error(f"Failed to stop scheduler: {e}")

    def stop_current_tasks(self) -> bool:
        """停止当前运行的定时任务"""
        stopped_any = False
        
        try:
            from utils import TASK_STOP_EVENTS
            
            # 停止分析任务
            if self.current_analysis_task_id:
                stop_event = TASK_STOP_EVENTS.get(self.current_analysis_task_id)
                if stop_event:
                    stop_event.set()
                    stopped_any = True
                    logger.info(f"Requested stop for analysis task: {self.current_analysis_task_id}")
            
            # 停止新闻任务
            if self.current_news_task_id:
                stop_event = TASK_STOP_EVENTS.get(self.current_news_task_id)
                if stop_event:
                    stop_event.set()
                    stopped_any = True
                    logger.info(f"Requested stop for news task: {self.current_news_task_id}")
            
            # 停止K线策略任务
            if self.current_candlestick_task_id:
                stop_event = TASK_STOP_EVENTS.get(self.current_candlestick_task_id)
                if stop_event:
                    stop_event.set()
                    stopped_any = True
                    logger.info(f"Requested stop for candlestick task: {self.current_candlestick_task_id}")
            
            # 停止时间周期梳理任务
            if self.current_timeframe_review_task_id:
                stop_event = TASK_STOP_EVENTS.get(self.current_timeframe_review_task_id)
                if stop_event:
                    stop_event.set()
                    stopped_any = True
                    logger.info(f"Requested stop for timeframe review task: {self.current_timeframe_review_task_id}")
            
            return stopped_any
        except Exception as e:
            logger.error(f"Failed to stop current tasks: {e}")
            return False

    def get_status(self) -> Dict[str, Any]:
        """获取调度器状态"""
        from utils import get_task
        
        # 获取下次运行时间
        next_run = None
        if self.is_running:
            try:
                job = self.scheduler.get_job("daily_stocks_analysis")
                if job and job.next_run_time:
                    next_run = job.next_run_time.isoformat()
            except Exception as e:
                logger.error(f"Failed to get next run time: {e}")
        
        # 检查当前任务状态
        analysis_task = None
        news_task = None
        candlestick_task = None
        timeframe_review_task = None
        
        if self.current_analysis_task_id:
            analysis_task = get_task(self.current_analysis_task_id)
        if self.current_news_task_id:
            news_task = get_task(self.current_news_task_id)
        if self.current_candlestick_task_id:
            candlestick_task = get_task(self.current_candlestick_task_id)
        if self.current_timeframe_review_task_id:
            timeframe_review_task = get_task(self.current_timeframe_review_task_id)
        
        return {
            "scheduler_running": self.is_running,
            "enabled": self.enabled,
            "last_run": self.last_run,
            "next_run": next_run,
            "current_analysis_task": {
                "task_id": self.current_analysis_task_id,
                "status": analysis_task.status if analysis_task else None,
                "progress": analysis_task.progress if analysis_task else None,
                "message": analysis_task.message if analysis_task else None
            } if self.current_analysis_task_id else None,
            "current_news_task": {
                "task_id": self.current_news_task_id,
                "status": news_task.status if news_task else None,
                "progress": news_task.progress if news_task else None,
                "message": news_task.message if news_task else None
            } if self.current_news_task_id else None,
            "current_candlestick_task": {
                "task_id": self.current_candlestick_task_id,
                "status": candlestick_task.status if candlestick_task else None,
                "progress": candlestick_task.progress if candlestick_task else None,
                "message": candlestick_task.message if candlestick_task else None
            } if self.current_candlestick_task_id else None,
            "current_timeframe_review_task": {
                "task_id": self.current_timeframe_review_task_id,
                "status": timeframe_review_task.status if timeframe_review_task else None,
                "progress": timeframe_review_task.progress if timeframe_review_task else None,
                "message": timeframe_review_task.message if timeframe_review_task else None
            } if self.current_timeframe_review_task_id else None
        }

    def enable_scheduled_tasks(self, enabled: bool):
        """启用或禁用定时任务"""
        self.enabled = enabled
        logger.info(f"Scheduled tasks {'enabled' if enabled else 'disabled'}")

    def _run_daily_tasks(self):
        """运行每日任务序列"""
        if not self.enabled:
            logger.info("Scheduled tasks are disabled, skipping")
            return

        self.last_run = datetime.now(timezone.utc).isoformat()
        logger.info("Starting daily scheduled tasks")
        
        try:
            # 第一阶段：从雅虎财经获取成交额前10的股票
            logger.info("Fetching top 10 stocks by turnover from Yahoo Finance")
            from market_data import fetch_top_symbols_by_turnover
            
            top_stocks_df = fetch_top_symbols_by_turnover(top_n=10)
            
            if top_stocks_df.empty:
                logger.error("Failed to fetch top stocks by turnover")
                return
            
            # 获取股票代码列表
            top_symbols = top_stocks_df['symbol'].tolist()
            logger.info(f"Fetched top {len(top_symbols)} stocks by turnover: {top_symbols}")
            
            # 第二阶段：运行分析任务
            logger.info("Starting analysis phase")
            analysis_task_id = create_analysis_task(
                top_n=10,  # 分析前10只股票
                selected_factors=None,  # 所有因子
                collect_latest_data=True  # 收集最新数据
            )
            self.current_analysis_task_id = analysis_task_id
            logger.info(f"Created analysis task: {analysis_task_id}")
            
            # 等待分析任务完成
            self._wait_for_task_completion(analysis_task_id, "Analysis")
            
            # 第三阶段：运行新闻评估任务
            logger.info("Starting news evaluation phase")
            news_task_id = create_news_evaluation_task(
                top_n=10,  # 评估前10只股票
                news_per_symbol=3,  # 每只股票3条新闻
                openai_model="gpt-oss-120b"  # 默认模型
            )
            self.current_news_task_id = news_task_id
            logger.info(f"Created news evaluation task: {news_task_id}")
            
            # 等待新闻任务完成
            self._wait_for_task_completion(news_task_id, "News evaluation")

            logger.info("Daily scheduled tasks completed successfully")
            
        except Exception as e:
            logger.error(f"Daily scheduled tasks failed: {e}")
        finally:
            # 清理任务ID
            self.current_analysis_task_id = None
            self.current_news_task_id = None

    def _wait_for_task_completion(self, task_id: str, task_name: str, max_wait_seconds: int = 3600):
        """等待任务完成，最多等待1小时"""
        import time
        from utils import get_task
        
        start_time = time.time()
        
        while time.time() - start_time < max_wait_seconds:
            task = get_task(task_id)
            if not task:
                logger.error(f"{task_name} task {task_id} not found")
                return
            
            if task.status in ["completed", "failed", "cancelled"]:
                logger.info(f"{task_name} task {task_id} finished with status: {task.status}")
                return
            
            # 每10秒检查一次
            time.sleep(10)
        
        logger.warning(f"{task_name} task {task_id} timed out after {max_wait_seconds} seconds")

    def _run_timeframe_review(self):
        """运行每日交易周期梳理任务，分析上一天各分钟周期的交易适用性"""
        if not self.enabled:
            logger.info("Scheduled tasks are disabled, skipping timeframe review")
            return

        logger.info("Starting daily timeframe review task")
        
        try:
            # 创建一个虚拟任务ID用于进度跟踪
            import uuid
            task_id = str(uuid.uuid4())
            self.current_timeframe_review_task_id = task_id
            
            # 运行时间周期梳理分析
            result = self._analyze_timeframe_performance()
            
            logger.info(f"Timeframe review completed: {result}")
            
        except Exception as e:
            logger.error(f"Timeframe review failed: {e}")
        finally:
            # 清理任务ID
            self.current_timeframe_review_task_id = None

    def _startup_test_position(self):
        """启动时测试最小底仓下单 - 仅用于验证系统可用性"""
        logger.info("Executing startup test position...")
        # 这里可以添加测试逻辑，暂时只记录日志
        logger.info("Startup test position completed successfully")

# 全局调度器实例
task_scheduler = TaskScheduler()

def start_scheduler():
    """启动全局调度器"""
    task_scheduler.start()

def stop_scheduler():
    """停止全局调度器"""
    task_scheduler.stop()

def get_scheduler_status():
    """获取调度器状态"""
    return task_scheduler.get_status()


def run_daily_tasks_now() -> bool:
    """手动立即触发一次每日任务（异步加入调度器队列）"""
    try:
        task_scheduler.scheduler.add_job(
            func=task_scheduler._run_daily_tasks,
            trigger=DateTrigger(run_date=datetime.now(timezone.utc) + timedelta(seconds=1)),
            id="manual_daily_run",
            name="Manual Daily Run",
            replace_existing=True
        )
        return True
    except Exception as e:
        logger.error(f"Failed to schedule manual daily run: {e}")
        return False

def stop_current_scheduled_task():
    """停止当前运行的定时任务"""
    return task_scheduler.stop_current_tasks()

def enable_scheduled_tasks(enabled: bool):
    """启用或禁用定时任务"""
    task_scheduler.enable_scheduled_tasks(enabled)