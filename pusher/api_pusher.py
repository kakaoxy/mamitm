# pusher/api_pusher.py
import logging
import requests
from config import Config
from pusher.push_result import PushResult, PushError
from typing import List, Dict, Any, Optional


logger = logging.getLogger(__name__)

class ApiPusher:
    def __init__(self, api_url: str = None, api_key: str = None):
        self.api_url = api_url or Config.API_PUSH_URL
        self.api_key = api_key or Config.API_KEY
        self.timeout = Config.PUSH_TIMEOUT
        self.retry_times = Config.PUSH_RETRY_TIMES
        if not self.api_key and Config.ENABLE_PUSH:
            logger.warning("API_KEY 未配置且推送已启用，推送将返回认证失败")
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "User-Agent": "MultiChannelHouseDataCrawler/1.0"
        })
        if self.api_key:
            self.session.headers.update({
                "X-API-Key": self.api_key
            })

    def _validate_api_key(self) -> bool:
        """验证API密钥是否已配置且有效"""
        if not self.api_key:
            logger.error("🔑 API密钥未配置，请在环境变量API_KEY或构造参数中设置")
            return False
        if not self.api_key.strip():
            logger.error("🔑 API密钥为空，请检查配置")
            return False
        return True

    def push_batch(self, records: List[Dict[str, Any]]) -> PushResult:
        if not records:
            logger.debug("📭 没有记录需要推送")
            return PushResult(0, 0, 0, [])

        if not self._validate_api_key():
            error_msg = "API密钥未配置或无效，推送已中止"
            logger.error(f"🚫 {error_msg}")
            return self._create_all_failed_result(len(records), records, error_msg)

        total = len(records)
        logger.info(f"📤 准备推送 {total} 条记录到 {self.api_url}")

        try:
            response = self._make_request_with_retry(records)
            
            if response is None:
                # 重试后仍然失败
                error_msg = "推送请求失败（重试后仍然失败）"
                logger.error(f"❌ {error_msg}")
                return self._create_all_failed_result(total, records, error_msg)

            if response.status_code == 200:
                return self._parse_success_response(response, total)
            elif response.status_code in (401, 403):
                return self._parse_auth_error_response(response, total, records)
            else:
                return self._parse_error_response(response, total, records)

        except requests.exceptions.Timeout:
            error_msg = f"请求超时（{self.timeout}秒）"
            logger.error(f"⏰ {error_msg}")
            return self._create_all_failed_result(total, records, error_msg)
        except requests.exceptions.ConnectionError as e:
            error_msg = f"连接错误: {str(e)}"
            logger.error(f"🔌 {error_msg}")
            return self._create_all_failed_result(total, records, error_msg)
        except Exception as e:
            logger.exception("💥 推送过程中发生未预期的异常")
            return self._create_all_failed_result(total, records, str(e))

    def _make_request_with_retry(self, records: List[Dict[str, Any]]) -> Optional[requests.Response]:
        """
        带重试机制的HTTP请求
        
        Args:
            records: 要推送的记录
            
        Returns:
            Response对象或None
        """
        for attempt in range(self.retry_times):
            try:
                if attempt > 0:
                    logger.info(f"🔄 第 {attempt + 1}/{self.retry_times} 次重试...")
                
                response = self.session.post(
                    self.api_url,
                    json=records,
                    timeout=self.timeout
                )
                return response
                
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
                if attempt < self.retry_times - 1:
                    logger.warning(f"⚠️  请求失败: {str(e)}，准备重试...")
                    continue
                else:
                    logger.error(f"❌ 重试 {self.retry_times} 次后仍然失败")
                    return None
            except Exception as e:
                logger.exception(f"💥 请求发生未预期的异常: {e}")
                return None
        
        return None

    def _parse_success_response(self, response: requests.Response, total: int) -> PushResult:
        """
        解析成功响应
        
        Args:
            response: HTTP响应
            total: 总记录数
            
        Returns:
            PushResult
        """
        try:
            resp_json = response.json()
            errors = [
                PushError(
                    index=e.get("index", -1),
                    source_property_id=e.get("source_property_id", "N/A"),
                    reason=e.get("reason", "Unknown error")
                )
                for e in resp_json.get("errors", [])
            ]
            result = PushResult(
                total=resp_json.get("total", total),
                success=resp_json.get("success", 0),
                failed=resp_json.get("failed", 0),
                errors=errors
            )
            logger.info(f"✅ 推送成功: {result.success} 条, 失败: {result.failed} 条")
            
            if result.has_errors():
                logger.warning(f"⚠️  有 {len(result.errors)} 条记录推送失败")
                for err in result.errors[:3]:  # 只显示前3条
                    logger.warning(f"   ❌ [{err.index}] {err.source_property_id}: {err.reason}")
                
                if len(result.errors) > 3:
                    logger.warning(f"   ... 还有 {len(result.errors) - 3} 条错误未显示")
            
            return result
            
        except Exception as e:
            logger.exception(f"💥 解析响应JSON失败: {e}")
            return self._create_all_failed_result(total, [], f"响应解析失败: {str(e)}")

    def _parse_auth_error_response(self, response: requests.Response, total: int, records: List[Dict[str, Any]]) -> PushResult:
        """
        解析认证失败响应（401/403）

        Args:
            response: HTTP响应
            total: 总记录数
            records: 原始记录

        Returns:
            PushResult
        """
        status_code = response.status_code
        if status_code == 401:
            error_msg = "API密钥认证失败（401 Unauthorized）"
        else:
            error_msg = "API密钥无权限访问（403 Forbidden）"

        try:
            error_detail = response.json().get("detail", response.json().get("error", {}).get("message", response.text))
            error_msg += f": {error_detail}"
        except Exception:
            error_msg += f": {response.text}"

        logger.error(f"🔐 {error_msg}")
        return self._create_all_failed_result(total, records, error_msg)

    def _parse_error_response(self, response: requests.Response, total: int, records: List[Dict[str, Any]]) -> PushResult:

        """

        解析错误响应

        

        Args:

            response: HTTP响应

            total: 总记录数

            records: 原始记录

            

        Returns:

            PushResult

        """

        error_msg = f"HTTP {response.status_code}"

        try:

            error_detail = response.json().get("error", {}).get("message", response.text)

            error_msg += f": {error_detail}"

        except Exception:

            error_msg += f": {response.text}"

        

        logger.error(f"❌ 推送失败: {error_msg}")

        return self._create_all_failed_result(total, records, error_msg)

    def _create_all_failed_result(self, total: int, records: List[Dict[str, Any]], reason: str) -> PushResult:
        """
        创建全部失败的结果
        
        Args:
            total: 总记录数
            records: 记录列表
            reason: 失败原因
            
        Returns:
            PushResult
        """
        errors = [
            PushError(i, rec.get("房源ID", "N/A"), reason)
            for i, rec in enumerate(records)
        ]
        return PushResult(total, 0, total, errors)