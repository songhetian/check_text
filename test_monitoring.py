"""
测试监控功能
"""

import logging
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__))))

from client.monitoring_client import MonitoringClient
from client.screen_capture import ScreenCapture
from client.ocr_processor import OCRProcessor
from client.text_matcher import TextMatcher
from shared.models import MonitorText, MonitorConfig

# 设置日志
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def test_monitoring():
    """测试监控功能"""
    logger.info("=" * 50)
    logger.info("开始测试监控功能")
    logger.info("=" * 50)

    # 1. 测试屏幕捕获
    logger.info("\n1. 测试屏幕捕获...")
    screen_capture = ScreenCapture()
    try:
        screen_image = screen_capture.capture_screen()
        if screen_image:
            logger.info(f"✓ 屏幕捕获成功，尺寸: {screen_image.size}")
        else:
            logger.error("✗ 屏幕捕获失败")
            return False
    except Exception as e:
        logger.error(f"✗ 屏幕捕获异常: {e}")
        return False

    # 2. 测试OCR识别
    logger.info("\n2. 测试OCR识别...")
    ocr_processor = OCRProcessor()
    try:
        texts = ocr_processor.extract_text(screen_image)
        if texts:
            logger.info(f"✓ OCR识别成功，识别到 {len(texts)} 个文字片段:")
            for i, text in enumerate(texts):
                logger.info(f"  {i+1}: {text[:100]}...")
        else:
            logger.warning("⚠ OCR识别未返回任何文字")
    except Exception as e:
        logger.error(f"✗ OCR识别异常: {e}")
        return False

    # 3. 测试文字合并
    logger.info("\n3. 测试文字合并...")
    try:
        combined_text = ocr_processor.process_text_results(texts)
        if combined_text.strip():
            logger.info(f"✓ 文字合并成功，总长度: {len(combined_text)} 字符")
            logger.info(f"  合并后的文本: {combined_text[:200]}...")
        else:
            logger.warning("⚠ 合并后的文本为空")
    except Exception as e:
        logger.error(f"✗ 文字合并异常: {e}")
        return False

    # 4. 测试文字匹配
    logger.info("\n4. 测试文字匹配...")
    text_matcher = TextMatcher()

    # 添加测试监控关键词
    test_keywords = ["你好", "错误", "警告", "异常"]
    for keyword in test_keywords:
        monitor_text = MonitorText(
            id=f"test_{keyword}",
            text=keyword,
            match_type="contains",
            enabled=True
        )
        text_matcher.add_pattern(monitor_text)
        logger.info(f"  添加监控关键词: {keyword}")

    logger.info(f"  当前监控关键词数量: {text_matcher.get_pattern_count()}")

    # 执行匹配
    try:
        matches = text_matcher.find_matches(combined_text)
        if matches:
            logger.info(f"✓ 找到 {len(matches)} 个匹配:")
            for match in matches:
                logger.info(f"  - 关键词: '{match.monitor_text.text}'")
                logger.info(f"    匹配内容: '{match.matched_content}'")
                logger.info(f"    位置: {match.start_position}-{match.end_position}")
        else:
            logger.warning(f"⚠ 未找到任何匹配")
            logger.info(f"  当前文本: {combined_text[:200]}...")
            logger.info(f"  监控关键词: {test_keywords}")
    except Exception as e:
        logger.error(f"✗ 文字匹配异常: {e}")
        return False

    # 5. 测试完整监控流程
    logger.info("\n5. 测试完整监控流程...")
    try:
        client = MonitoringClient("test_client", "test_user")

        # 设置配置
        monitor_texts = [
            MonitorText(id="test_你好", text="你好", match_type="contains", enabled=True),
            MonitorText(id="test_错误", text="错误", match_type="contains", enabled=True),
        ]
        config = MonitorConfig(
            monitor_texts=monitor_texts,
            scan_interval=3,
            scan_region=None,
            match_modes=["contains", "exact", "regex"]
        )
        client.update_config(config)

        logger.info(f"✓ 配置已更新，监控关键词数: {len(monitor_texts)}")

        # 执行一次扫描
        logger.info("  执行扫描...")
        client._perform_scan()

        logger.info("✓ 完整监控流程测试完成")
    except Exception as e:
        logger.error(f"✗ 完整监控流程异常: {e}")
        import traceback
        traceback.print_exc()
        return False

    logger.info("\n" + "=" * 50)
    logger.info("所有测试完成")
    logger.info("=" * 50)

    return True

if __name__ == "__main__":
    try:
        success = test_monitoring()
        sys.exit(0 if success else 1)
    except Exception as e:
        logger.error(f"测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
