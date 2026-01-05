"""
错误恢复工具模块
提供统一的错误处理和恢复机制
"""

import logging
import time
import functools
from typing import Callable, Any, Optional, Type, Union, List
from shared.utils import RetryHelper


class ErrorRecoveryManager:
    """错误恢复管理器"""

    def __init__(self, logger: Optional[logging.Logger] = None):
        self.logger = logger or logging.getLogger(__name__)

    def with_retry(
        self,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        backoff_factor: float = 2.0,
        exceptions: Union[Type[Exception], tuple] = Exception,
        on_retry: Optional[Callable[[int, Exception], None]] = None,
        on_failure: Optional[Callable[[Exception], Any]] = None,
    ):
        """
        装饰器：为函数添加重试机制

        Args:
            max_attempts: 最大尝试次数
            base_delay: 基础延迟时间（秒）
            max_delay: 最大延迟时间（秒）
            backoff_factor: 退避倍数
            exceptions: 需要重试的异常类型
            on_retry: 重试时的回调函数
            on_failure: 最终失败时的回调函数
        """

        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                last_exception = None

                for attempt in range(max_attempts):
                    try:
                        return func(*args, **kwargs)

                    except exceptions as e:
                        last_exception = e

                        if attempt < max_attempts - 1:
                            delay = RetryHelper.exponential_backoff(
                                attempt, base_delay, max_delay
                            )

                            self.logger.warning(
                                f"函数 {func.__name__} 执行失败 (尝试 {attempt + 1}/{max_attempts}): {e}"
                            )

                            if on_retry:
                                try:
                                    on_retry(attempt + 1, e)
                                except Exception as callback_error:
                                    self.logger.error(f"重试回调失败: {callback_error}")

                            time.sleep(delay)
                        else:
                            self.logger.error(
                                f"函数 {func.__name__} 达到最大重试次数，最终失败: {e}"
                            )

                # 所有尝试都失败
                if on_failure:
                    try:
                        return on_failure(last_exception)
                    except Exception as callback_error:
                        self.logger.error(f"失败回调执行失败: {callback_error}")

                # 重新抛出最后一个异常
                raise last_exception

            return wrapper

        return decorator

    def safe_execute(
        self,
        func: Callable,
        *args,
        default_return: Any = None,
        log_errors: bool = True,
        **kwargs,
    ) -> Any:
        """
        安全执行函数，捕获所有异常

        Args:
            func: 要执行的函数
            *args: 函数参数
            default_return: 异常时的默认返回值
            log_errors: 是否记录错误日志
            **kwargs: 函数关键字参数

        Returns:
            函数执行结果或默认值
        """
        try:
            return func(*args, **kwargs)
        except Exception as e:
            if log_errors:
                self.logger.error(f"安全执行函数 {func.__name__} 失败: {e}")
            return default_return

    def circuit_breaker(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 60.0,
        expected_exception: Type[Exception] = Exception,
    ):
        """
        断路器装饰器：在连续失败达到阈值时暂时停止调用

        Args:
            failure_threshold: 失败阈值
            recovery_timeout: 恢复超时时间（秒）
            expected_exception: 预期的异常类型
        """

        def decorator(func: Callable) -> Callable:
            # 使用函数属性存储状态
            func._failure_count = 0
            func._last_failure_time = 0
            func._circuit_open = False

            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                current_time = time.time()

                # 检查断路器是否应该恢复
                if func._circuit_open:
                    if current_time - func._last_failure_time > recovery_timeout:
                        func._circuit_open = False
                        func._failure_count = 0
                        self.logger.info(f"断路器恢复: {func.__name__}")
                    else:
                        raise RuntimeError(
                            f"断路器开启，函数 {func.__name__} 暂时不可用"
                        )

                try:
                    result = func(*args, **kwargs)
                    # 成功执行，重置失败计数
                    func._failure_count = 0
                    return result

                except expected_exception as e:
                    func._failure_count += 1
                    func._last_failure_time = current_time

                    if func._failure_count >= failure_threshold:
                        func._circuit_open = True
                        self.logger.error(
                            f"断路器开启: {func.__name__} 连续失败 {failure_threshold} 次"
                        )

                    raise e

            return wrapper

        return decorator

    def graceful_shutdown(
        self, cleanup_functions: List[Callable] = None, timeout: float = 30.0
    ):
        """
        优雅关闭处理器

        Args:
            cleanup_functions: 清理函数列表
            timeout: 清理超时时间
        """
        cleanup_functions = cleanup_functions or []

        def cleanup():
            self.logger.info("开始优雅关闭...")

            for i, cleanup_func in enumerate(cleanup_functions):
                try:
                    self.logger.debug(f"执行清理函数 {i + 1}/{len(cleanup_functions)}")
                    cleanup_func()
                except Exception as e:
                    self.logger.error(f"清理函数 {cleanup_func.__name__} 执行失败: {e}")

            self.logger.info("优雅关闭完成")

        return cleanup

    def resource_manager(
        self,
        acquire_func: Callable,
        release_func: Callable,
        max_acquire_attempts: int = 3,
    ):
        """
        资源管理器：确保资源的正确获取和释放

        Args:
            acquire_func: 资源获取函数
            release_func: 资源释放函数
            max_acquire_attempts: 最大获取尝试次数
        """

        class ResourceManager:
            def __init__(self, error_manager: "ErrorRecoveryManager"):
                self.error_manager = error_manager
                self.resource = None

            def __enter__(self):
                for attempt in range(max_acquire_attempts):
                    try:
                        self.resource = acquire_func()
                        return self.resource
                    except Exception as e:
                        self.error_manager.logger.warning(
                            f"资源获取失败 (尝试 {attempt + 1}/{max_acquire_attempts}): {e}"
                        )
                        if attempt < max_acquire_attempts - 1:
                            time.sleep(RetryHelper.exponential_backoff(attempt))
                        else:
                            raise

            def __exit__(self, exc_type, exc_val, exc_tb):
                if self.resource is not None:
                    try:
                        release_func(self.resource)
                    except Exception as e:
                        self.error_manager.logger.error(f"资源释放失败: {e}")

        return ResourceManager(self)


# 全局错误恢复管理器实例
_global_error_manager = ErrorRecoveryManager()


# 便捷函数
def with_retry(*args, **kwargs):
    """全局重试装饰器"""
    return _global_error_manager.with_retry(*args, **kwargs)


def safe_execute(*args, **kwargs):
    """全局安全执行函数"""
    return _global_error_manager.safe_execute(*args, **kwargs)


def circuit_breaker(*args, **kwargs):
    """全局断路器装饰器"""
    return _global_error_manager.circuit_breaker(*args, **kwargs)


# 常用的错误恢复装饰器
def network_retry(max_attempts: int = 3, base_delay: float = 1.0):
    """网络操作重试装饰器"""
    return with_retry(
        max_attempts=max_attempts,
        base_delay=base_delay,
        exceptions=(ConnectionError, TimeoutError, OSError),
    )


def file_operation_retry(max_attempts: int = 2, base_delay: float = 0.5):
    """文件操作重试装饰器"""
    return with_retry(
        max_attempts=max_attempts,
        base_delay=base_delay,
        exceptions=(IOError, OSError, PermissionError),
    )


def ocr_retry(max_attempts: int = 2, base_delay: float = 1.0):
    """OCR操作重试装饰器"""
    return with_retry(
        max_attempts=max_attempts,
        base_delay=base_delay,
        exceptions=(RuntimeError, MemoryError, ImportError),
    )
