"""
性能优化器
用于解决UI卡顿和其他性能问题
"""

import threading
import time
import queue
import gc
from typing import Callable, Any, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
import weakref
import psutil
import os


class PerformanceOptimizer:
    """性能优化器"""

    def __init__(self):
        self.main_thread_id = threading.get_ident()
        self.executor = ThreadPoolExecutor(max_workers=4)
        self.ui_update_queue = queue.Queue()
        self.ui_update_callback = None

        # 性能监控
        self.fps_counter = FPSCounter()
        self.memory_monitor = MemoryMonitor()

        # 任务节流器
        self.throttle_manager = ThrottleManager()

        # UI更新节流
        self.ui_update_throttle = ThrottleManager()

    def run_in_background(self, func: Callable, *args, **kwargs) -> Any:
        """在后台线程中运行函数"""
        future = self.executor.submit(func, *args, **kwargs)
        return future

    def run_ui_update(self, func: Callable, *args, **kwargs):
        """安全地在UI线程中更新界面"""
        if threading.get_ident() != self.main_thread_id:
            # 不在主线程中，使用队列传递
            self.ui_update_queue.put((func, args, kwargs))
        else:
            # 在主线程中，直接执行
            try:
                return func(*args, **kwargs)
            except Exception as e:
                print(f"UI更新错误: {e}")

    def process_ui_updates(self):
        """处理UI更新队列"""
        updates = []
        try:
            while True:
                updates.append(self.ui_update_queue.get_nowait())
        except queue.Empty:
            pass

        for func, args, kwargs in updates:
            try:
                func(*args, **kwargs)
            except Exception as e:
                print(f"处理UI更新时出错: {e}")

    def throttle_ui_update(
        self, key: str, func: Callable, delay: float = 0.1, *args, **kwargs
    ):
        """节流UI更新，避免频繁更新导致卡顿"""
        return self.ui_update_throttle.throttle(key, func, delay, *args, **kwargs)

    def get_performance_stats(self) -> dict:
        """获取性能统计信息"""
        return {
            "fps": self.fps_counter.get_fps(),
            "memory_usage": self.memory_monitor.get_memory_usage(),
            "cpu_usage": self.memory_monitor.get_cpu_usage(),
            "active_threads": threading.active_count(),
        }

    def cleanup(self):
        """清理资源"""
        self.executor.shutdown(wait=True)
        if hasattr(self, "ui_update_queue"):
            self.ui_update_queue = None


class FPSCounter:
    """FPS计数器"""

    def __init__(self):
        self.frame_times = []
        self.max_samples = 60  # 计算最近60帧的平均FPS

    def tick(self):
        """标记一帧"""
        current_time = time.time()

        # 移除过旧的时间戳
        cutoff_time = current_time - 1.0  # 1秒前的时间
        self.frame_times = [t for t in self.frame_times if t > cutoff_time]

        # 添加当前时间
        self.frame_times.append(current_time)

    def get_fps(self) -> float:
        """获取当前FPS"""
        if len(self.frame_times) < 2:
            return 0.0

        time_span = self.frame_times[-1] - self.frame_times[0]
        if time_span <= 0:
            return 0.0

        return len(self.frame_times) / time_span if time_span > 0 else 0.0


class MemoryMonitor:
    """内存监控器"""

    def __init__(self):
        self.process = psutil.Process(os.getpid())

    def get_memory_usage(self) -> float:
        """获取内存使用率（MB）"""
        try:
            memory_info = self.process.memory_info()
            return memory_info.rss / 1024 / 1024  # 转换为MB
        except:
            return 0.0

    def get_cpu_usage(self) -> float:
        """获取CPU使用率"""
        try:
            return self.process.cpu_percent()
        except:
            return 0.0

    def force_gc(self):
        """强制垃圾回收"""
        collected = gc.collect()
        return collected


class ThrottleManager:
    """节流管理器"""

    def __init__(self):
        self.last_calls = {}
        self.lock = threading.Lock()

    def throttle(self, key: str, func: Callable, delay: float, *args, **kwargs):
        """
        节流函数调用

        Args:
            key: 节流键，相同键共享节流计时器
            func: 要执行的函数
            delay: 最小调用间隔（秒）
            *args, **kwargs: 函数参数
        """
        current_time = time.time()

        with self.lock:
            last_call_time = self.last_calls.get(key, 0)

            if current_time - last_call_time >= delay:
                self.last_calls[key] = current_time
                # 在新线程中执行，避免阻塞当前线程
                threading.Thread(
                    target=func, args=args, kwargs=kwargs, daemon=True
                ).start()
                return True
            else:
                # 被节流，不执行
                return False


class OptimizedOCRProcessor:
    """优化的OCR处理器"""

    def __init__(self):
        self.optimizer = PerformanceOptimizer()
        self.ocr_lock = threading.Lock()
        self._ocr_instance = None

    @property
    def ocr_instance(self):
        """懒加载OCR实例"""
        if self._ocr_instance is None:
            import easyocr

            self._ocr_instance = easyocr.Reader(["ch_sim", "en"])
        return self._ocr_instance

    def extract_text_async(self, image, callback: Optional[Callable] = None):
        """异步提取文字"""

        def _extract():
            try:
                with self.ocr_lock:
                    results = self.ocr_instance.readtext(image)
                if callback:
                    callback(results)
                return results
            except Exception as e:
                print(f"OCR处理错误: {e}")
                if callback:
                    callback([])
                return []

        return self.optimizer.run_in_background(_extract)


class OptimizedImageProcessor:
    """优化的图像处理器"""

    def __init__(self):
        self.optimizer = PerformanceOptimizer()
        self.cache = {}  # 简单的图像缓存
        self.max_cache_size = 100

    def process_image_async(
        self, image, operation: str, callback: Optional[Callable] = None, **kwargs
    ):
        """异步处理图像"""

        def _process():
            try:
                from PIL import Image, ImageEnhance
                import numpy as np

                # 根据操作类型处理图像
                if operation == "resize":
                    width = kwargs.get("width", 800)
                    height = kwargs.get("height", 600)
                    processed_image = image.resize(
                        (width, height), Image.Resampling.LANCZOS
                    )
                elif operation == "enhance":
                    factor = kwargs.get("factor", 1.2)
                    enhancer = ImageEnhance.Brightness(image)
                    processed_image = enhancer.enhance(factor)
                else:
                    processed_image = image  # 默认不处理

                if callback:
                    callback(processed_image)
                return processed_image
            except Exception as e:
                print(f"图像处理错误: {e}")
                if callback:
                    callback(None)
                return None

        return self.optimizer.run_in_background(_process)

    def get_cached_image(self, image_key: str):
        """获取缓存的图像"""
        return self.cache.get(image_key)

    def cache_image(self, image_key: str, image):
        """缓存图像"""
        if len(self.cache) >= self.max_cache_size:
            # 清理最旧的缓存项
            oldest_key = next(iter(self.cache))
            del self.cache[oldest_key]

        self.cache[image_key] = image


class OptimizedWebSocketClient:
    """优化的WebSocket客户端"""

    def __init__(self, *args, **kwargs):
        from client.websocket_client import WebSocketClient

        self._client = WebSocketClient(*args, **kwargs)
        self.optimizer = PerformanceOptimizer()
        self.message_queue = queue.Queue()
        self.processing_thread = None
        self._stop_event = threading.Event()

    def start_message_processor(self):
        """启动消息处理器"""
        if self.processing_thread is None or not self.processing_thread.is_alive():
            self.processing_thread = threading.Thread(
                target=self._process_messages, daemon=True
            )
            self.processing_thread.start()

    def _process_messages(self):
        """处理消息队列"""
        while not self._stop_event.is_set():
            try:
                # 批量处理消息，减少UI更新频率
                messages = []
                try:
                    while len(messages) < 10:  # 每次最多处理10条消息
                        message = self.message_queue.get(timeout=0.1)
                        messages.append(message)
                except queue.Empty:
                    pass

                if messages:
                    for msg in messages:
                        # 在后台处理消息，避免阻塞
                        self.optimizer.run_in_background(self._handle_message, msg)

            except Exception as e:
                print(f"消息处理错误: {e}")

    def _handle_message(self, message):
        """处理单个消息"""
        # 实际的消息处理逻辑
        self._client._handle_message(message)

    def send_message_async(self, message: dict):
        """异步发送消息"""

        def _send():
            try:
                return self._client._send_message(message)
            except Exception as e:
                print(f"发送消息失败: {e}")
                return False

        return self.optimizer.run_in_background(_send)

    def stop(self):
        """停止客户端"""
        self._stop_event.set()
        if self.processing_thread:
            self.processing_thread.join(timeout=1.0)
        self._client.stop()


class OptimizedMonitoringClient:
    """优化的监控客户端"""

    def __init__(self, client_id: str, user_name: str):
        from client.monitoring_client import MonitoringClient

        self._client = MonitoringClient(client_id, user_name)
        self.optimizer = PerformanceOptimizer()
        self.scan_throttle = ThrottleManager()
        self.ui_throttle = ThrottleManager()

        # 替换性能关键组件
        self._client.ocr_processor = OptimizedOCRProcessor()
        self._client.screenshot_processor = OptimizedImageProcessor()

    def start_monitoring(self):
        """开始监控（优化版）"""
        if self._client.is_monitoring:
            return False

        self._client.is_monitoring = True
        self._client._stop_event.clear()

        # 在后台线程中运行监控循环
        self._client._monitoring_thread = threading.Thread(
            target=self._optimized_monitoring_loop,
            name=f"OptimizedMonitoringThread-{self._client.client_id}",
            daemon=True,
        )
        self._client._monitoring_thread.start()

        return True

    def _optimized_monitoring_loop(self):
        """优化的监控循环"""
        self._client.logger.info("优化监控循环开始")

        while not self._client._stop_event.is_set() and self._client.is_monitoring:
            try:
                # 使用节流器控制扫描频率
                success = self.scan_throttle.throttle(
                    "scan",
                    self._optimized_perform_scan,
                    self._client.config.scan_interval if self._client.config else 3,
                )

                if not success:
                    # 如果被节流，短暂等待
                    time.sleep(0.1)
                    continue

                # 检查停止信号
                if self._client._stop_event.wait(timeout=0.1):
                    break

            except Exception as e:
                self._client.logger.error(f"优化监控循环出错: {e}")
                time.sleep(1)  # 出错时等待1秒

        self._client.logger.info("优化监控循环结束")

    def _optimized_perform_scan(self):
        """优化的扫描执行"""
        scan_start_time = time.time()

        try:
            # 1. 捕获屏幕（异步执行）
            screen_image = self._client.screen_capture.capture_screen()
            if screen_image is None:
                self._client.logger.warning("屏幕图像为空，跳过此次扫描")
                return

            # 2. OCR文字识别（异步执行）
            ocr_future = self._client.ocr_processor.extract_text_async(screen_image)
            extracted_texts = ocr_future.result(timeout=10)  # 10秒超时

            if not extracted_texts:
                self._client.logger.debug("未识别到文字，跳过匹配检查")
                return

            # 3. 合并文字
            combined_text = self._client.ocr_processor.process_text_results(
                extracted_texts
            )
            if not combined_text.strip():
                self._client.logger.debug("合并后的文字为空，跳过匹配检查")
                return

            # 4. 查找匹配（异步执行）
            matches = self._client.text_matcher.find_matches(combined_text)

            # 5. 处理匹配结果（异步执行）
            for match in matches:
                self.optimizer.run_in_background(
                    self._optimized_handle_match, match, screen_image, combined_text
                )

            # 记录扫描性能
            scan_duration = time.time() - scan_start_time
            if scan_duration > 5.0:
                self._client.logger.warning(f"扫描耗时过长: {scan_duration:.2f}秒")

        except MemoryError as e:
            self._client.logger.error(f"内存不足，跳过此次扫描: {e}")
            gc.collect()
        except Exception as e:
            self._client.logger.error(f"优化屏幕扫描失败: {e}")

    def _optimized_handle_match(self, match, screen_image, original_text):
        """优化的匹配处理"""
        try:
            # 捕获匹配区域截图
            screenshot_data = (
                self._client.screenshot_processor.capture_match_screenshot(screen_image)
            )

            # 压缩截图
            if screenshot_data:
                screenshot_data = self._client.screenshot_processor.compress_screenshot(
                    screenshot_data, quality=85, max_size=(800, 600)
                )

            # 创建匹配事件
            from shared.models import MatchEvent
            from datetime import datetime

            match_event = MatchEvent(
                client_id=self._client.client_id,
                user_name=self._client.user_name,
                matched_text=match.matched_content,
                original_text=original_text,
                timestamp=datetime.now(),
                screen_region=self._client.screen_capture.get_capture_region(),
                match_type=match.monitor_text.match_type,
                screenshot_data=screenshot_data,
            )

            # 节流UI更新
            self.ui_throttle.throttle(
                "match_found",
                lambda: (
                    self._client.on_match_found(match_event)
                    if self._client.on_match_found
                    else None
                ),
                0.5,  # 每0.5秒最多更新一次UI
            )

            # 发送匹配事件到服务器（异步执行）
            if self._client.connected_to_server:
                self.optimizer.run_in_background(
                    self._send_match_event_async, match_event
                )

            self._client.logger.info(
                f"发现匹配: '{match.matched_content}' (类型: {match.monitor_text.match_type})"
            )

        except Exception as e:
            self._client.logger.error(f"处理匹配结果失败: {e}")

    def _send_match_event_async(self, match_event):
        """异步发送匹配事件"""
        if (
            self._client.websocket_client.loop
            and not self._client.websocket_client.loop.is_closed()
        ):
            import asyncio

            future = asyncio.run_coroutine_threadsafe(
                self._client.websocket_client.send_match_event(match_event),
                self._client.websocket_client.loop,
            )
            try:
                future.result(timeout=5.0)
            except asyncio.TimeoutError:
                self._client.logger.warning("发送匹配事件超时")
            except Exception as e:
                self._client.logger.error(f"发送匹配事件异常: {e}")

    def stop_monitoring(self):
        """停止监控"""
        self._client.stop_monitoring()

    def shutdown(self):
        """关闭客户端"""
        self._client.shutdown()
        self.optimizer.cleanup()


# 便捷函数
def get_performance_optimizer() -> PerformanceOptimizer:
    """获取性能优化器实例"""
    return PerformanceOptimizer()


def optimize_ocr_processing(image, callback: Optional[Callable] = None):
    """优化OCR处理"""
    processor = OptimizedOCRProcessor()
    return processor.extract_text_async(image, callback)


def optimize_image_processing(
    image, operation: str, callback: Optional[Callable] = None, **kwargs
):
    """优化图像处理"""
    processor = OptimizedImageProcessor()
    return processor.process_image_async(image, operation, callback, **kwargs)
