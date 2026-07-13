# pusher/api_pusher.py
import json
import logging
import subprocess
import sys
from typing import List, Dict, Any, Optional

from config import Config
from pusher.push_result import PushResult, PushError

logger = logging.getLogger(__name__)


# 独立子进程推送脚本，规避 Windows 下 "OPENSSL_Uplink: no OPENSSL_Applink" 崩溃。
# 根因有二：
#   1. mitmproxy 主进程加载了 cryptography/pyOpenSSL 的 OpenSSL，与 Python ssl
#      模块的 OpenSSL 冲突 —— 用独立子进程（不导入 mitmproxy）隔离。
#   2. python-build-standalone 的 OpenSSL 在 Windows 下缺少 OPENSSL_Applink，
#      任何 FILE* 操作（load_default_certs / load_verify_locations(cafile=...)）
#      都会崩溃 —— 用 urllib3 + 自定义 ssl_context + cadata 内存加载 CA 绕开。
# 因此子进程用 urllib3.PoolManager(ssl_context=...) 而非 requests，且 ssl_context
# 只用 cadata 加载 CA，绝不调用 load_default_certs。
_PUSH_WORKER_SCRIPT = r'''
import json
import sys
import ssl
import certifi
import urllib3


def _build_ssl_context():
    # 用 cadata 内存加载 CA，规避 OpenSSL applink 崩溃（load_default_certs
    # /load_verify_locations(cafile=...) 会走 FILE* 触发崩溃）。
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    with open(certifi.where(), "r", encoding="ascii") as f:
        ctx.load_verify_locations(cadata=f.read())
    return ctx


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception as e:
        sys.stdout.write(json.dumps({"ok": False, "error": "bad payload: %s" % e}))
        return

    api_url = payload["api_url"]
    api_key = payload.get("api_key") or ""
    timeout = payload["timeout"]
    records = payload["records"]

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "MultiChannelHouseDataCrawler/1.0",
    }
    if api_key:
        headers["X-API-Key"] = api_key

    # 直接用 urllib3 + 自定义 ssl_context，避免 requests 的 cert_verify
    # 再次触发 load_default_certs（FILE* → applink 崩溃）。
    http = urllib3.PoolManager(ssl_context=_build_ssl_context())

    try:
        resp = http.request(
            "POST",
            api_url,
            body=json.dumps(records),
            headers=headers,
            timeout=timeout,
        )
        sys.stdout.write(json.dumps({
            "ok": True,
            "status_code": resp.status,
            "text": resp.data.decode("utf-8", errors="replace"),
        }))
    except Exception as e:
        sys.stdout.write(json.dumps({
            "ok": False,
            "error": "%s: %s" % (type(e).__name__, e),
        }))


main()
'''


class _SimpleResponse:
    """轻量响应对象，封装子进程返回的 HTTP 响应数据，兼容原有调用。"""

    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self.text = text

    def json(self) -> Any:
        return json.loads(self.text)


class ApiPusher:
    def __init__(self, api_url: str = None, api_key: str = None):
        self.api_url = api_url or Config.API_PUSH_URL
        self.api_key = api_key or Config.API_KEY
        self.timeout = Config.PUSH_TIMEOUT
        self.retry_times = Config.PUSH_RETRY_TIMES
        if not self.api_key and Config.ENABLE_PUSH:
            logger.warning("API_KEY 未配置且推送已启用，推送将返回认证失败")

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
                return self._parse_success_response(response, total, records)
            elif response.status_code in (401, 403):
                return self._parse_auth_error_response(response, total, records)
            else:
                return self._parse_error_response(response, total, records)

        except Exception as e:
            # 主进程不再直接发起 HTTP 请求，网络层错误已在子进程中处理并
            # 通过返回值传递；此处仅兜底未预期异常。
            logger.exception("💥 推送过程中发生未预期的异常")
            return self._create_all_failed_result(total, records, str(e))

    def _make_request_with_retry(self, records: List[Dict[str, Any]]) -> Optional[_SimpleResponse]:
        """
        带重试机制的HTTP请求

        实际请求在独立子进程中执行，以规避 mitmproxy 主进程内的 OpenSSL
        冲突。子进程通过 stdin 接收 JSON 载荷，通过 stdout 返回 JSON 结果。

        Args:
            records: 要推送的记录

        Returns:
            _SimpleResponse 对象或None（重试耗尽）
        """
        payload = {
            "api_url": self.api_url,
            "api_key": self.api_key,
            "timeout": self.timeout,
            "records": records,
        }

        last_error = "未知错误"
        for attempt in range(self.retry_times):
            if attempt > 0:
                logger.info(f"🔄 第 {attempt + 1}/{self.retry_times} 次重试...")

            try:
                result = self._run_push_subprocess(payload)
            except subprocess.TimeoutExpired:
                last_error = f"子进程超时（{self.timeout}秒）"
                logger.warning(f"⚠️  {last_error}，准备重试...")
                continue
            except Exception as e:
                last_error = f"子进程执行异常: {e}"
                logger.warning(f"⚠️  {last_error}，准备重试...")
                continue

            if result is None:
                last_error = "子进程无有效输出"
                if attempt < self.retry_times - 1:
                    logger.warning(f"⚠️  {last_error}，准备重试...")
                    continue
                break

            if not result.get("ok"):
                last_error = result.get("error", "未知错误")
                if attempt < self.retry_times - 1:
                    logger.warning(f"⚠️  请求失败: {last_error}，准备重试...")
                    continue
                break

            return _SimpleResponse(result["status_code"], result["text"])

        logger.error(f"❌ 重试 {self.retry_times} 次后仍然失败: {last_error}")
        return None

    def _run_push_subprocess(self, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """启动独立子进程发起推送请求，返回子进程输出的结果字典"""
        proc = subprocess.run(
            [sys.executable, "-c", _PUSH_WORKER_SCRIPT],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=self.timeout + 15,  # 网络超时 + 子进程启动缓冲
            check=False,
            encoding="utf-8",
        )

        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()
            logger.error(f"❌ 推送子进程退出码 {proc.returncode}: {stderr}")
            return None

        stdout = (proc.stdout or "").strip()
        if not stdout:
            logger.error("❌ 推送子进程无输出")
            return None

        try:
            return json.loads(stdout)
        except json.JSONDecodeError as e:
            logger.error(f"❌ 推送子进程输出解析失败: {e}")
            return None

    def _parse_success_response(self, response: _SimpleResponse, total: int,
                                records: List[Dict[str, Any]]) -> PushResult:
        """
        解析成功响应

        Args:
            response: HTTP响应
            total: 总记录数
            records: 原始记录（用于在部分失败时回填 failed_records 供上层重试）

        Returns:
            PushResult
        """
        try:
            resp_json = response.json()
            raw_errors = resp_json.get("errors", [])
            errors = [
                PushError(
                    index=e.get("index", -1),
                    source_property_id=e.get("source_property_id", "N/A"),
                    reason=e.get("reason", "Unknown error")
                )
                for e in raw_errors
            ]
            # 根据 errors.index 回填失败原始记录，供 AsyncPushWorker 跨批次重试。
            # index 越界或为 -1 时跳过（防御性处理，避免服务端返回异常 index）。
            failed_records: List[Dict[str, Any]] = []
            for e in raw_errors:
                idx = e.get("index", -1)
                if isinstance(idx, int) and 0 <= idx < len(records):
                    failed_records.append(records[idx])

            result = PushResult(
                total=resp_json.get("total", total),
                success=resp_json.get("success", 0),
                failed=resp_json.get("failed", 0),
                errors=errors,
                failed_records=failed_records,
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
            return self._create_all_failed_result(total, records, f"响应解析失败: {str(e)}")

    def _parse_auth_error_response(self, response: _SimpleResponse, total: int, records: List[Dict[str, Any]]) -> PushResult:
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

    def _parse_error_response(self, response: _SimpleResponse, total: int, records: List[Dict[str, Any]]) -> PushResult:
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
        # 整批失败时，原始 records 全部作为 failed_records 返回，供上层重试。
        # 注意：401/403 认证类失败重试无意义，由上层根据 reason 判断是否重试。
        return PushResult(total, 0, total, errors, failed_records=list(records))
