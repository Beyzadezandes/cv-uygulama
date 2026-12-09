"""CrowdAI istemcisi.

CrowdAI, OpenAI uyumlu bir sohbet tamamlama uç noktası (`POST {base}/chat/completions`)
üzerinden bağlanır; adres, model ve anahtar ortam değişkenlerinden gelir. Anahtar
tanımlı değilse istemci "yapılandırılmamış" sayılır ve çağıran katman deterministik
yerel motora düşer.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import httpx

from jobmatch.core.config import Settings, get_settings


class CrowdAIError(RuntimeError):
    """CrowdAI çağrısı başarısız olduğunda yükseltilir."""


class CrowdAINotConfigured(CrowdAIError):
    """API anahtarı veya adres tanımlı değil."""


@dataclass
class CrowdAIResponse:
    data: Dict[str, Any]
    model: str
    usage: Dict[str, Any] = field(default_factory=dict)
    latency_ms: int = 0
    raw_text: str = ""


_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE | re.MULTILINE)


def extract_json_object(text: str) -> Dict[str, Any]:
    """Model yanıtından JSON nesnesini ayıklar (kod bloğu sarmalayıcılarına toleranslı)."""
    if not text or not text.strip():
        raise ValueError("Boş yanıt")
    cleaned = _FENCE_RE.sub("", text).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("Yanıt içinde JSON nesnesi bulunamadı")
        parsed = json.loads(cleaned[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Yanıt bir JSON nesnesi değil")
    return parsed


class CrowdAIClient:
    def __init__(
        self,
        settings: Optional[Settings] = None,
        transport: Optional[httpx.BaseTransport] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self._transport = transport
        self._sleep = sleep_fn

    @property
    def configured(self) -> bool:
        return self.settings.crowdai_configured

    def _endpoint(self) -> str:
        return self.settings.crowdai_base_url.rstrip("/") + "/chat/completions"

    def _client(self) -> httpx.Client:
        return httpx.Client(
            timeout=self.settings.crowdai_timeout_seconds,
            transport=self._transport,
            headers={
                "Content-Type": "application/json",
                # Yerel model sunucuları (Ollama vb.) anahtar istemez.
                **({"Authorization": f"Bearer {self.settings.crowdai_api_key}"} if self.settings.crowdai_api_key else {}),
            },
        )

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_tokens: int = 1600,
    ) -> CrowdAIResponse:
        """Sistem + kullanıcı istemiyle JSON nesnesi üretir; geçersiz JSON'da yeniden dener."""
        if not self.configured:
            raise CrowdAINotConfigured("Dil modeli tanımlı değil: .env içinde LLM_BASE_URL, LLM_MODEL ve LLM_API_KEY.")

        messages: List[Dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        payload: Dict[str, Any] = {
            "model": self.settings.crowdai_model,
            "messages": messages,
            "temperature": self.settings.crowdai_temperature,
            "max_tokens": max_tokens,
        }
        if self.settings.crowdai_json_mode:
            payload["response_format"] = {"type": "json_object"}

        retries = self.settings.crowdai_max_retries
        json_mode = self.settings.crowdai_json_mode
        last_error = "bilinmeyen hata"

        with self._client() as client:
            attempt = 0
            while True:
                started = time.perf_counter()
                try:
                    response = client.post(self._endpoint(), json=payload)
                except httpx.HTTPError as exc:
                    last_error = f"ağ hatası: {exc}"
                    if attempt < retries:
                        self._sleep(1.0 * (2**attempt))
                        attempt += 1
                        continue
                    raise CrowdAIError(last_error) from exc

                if response.status_code in (401, 403):
                    raise CrowdAIError(f"CrowdAI kimlik doğrulaması başarısız (HTTP {response.status_code}).")

                if response.status_code == 400 and json_mode:
                    # Sağlayıcı response_format desteklemiyor olabilir; onsuz yeniden dene.
                    json_mode = False
                    payload.pop("response_format", None)
                    last_error = "response_format reddedildi"
                    continue  # deneme sayacını tüketmeden yeniden gönder

                if response.status_code == 429 or response.status_code >= 500:
                    last_error = f"HTTP {response.status_code}"
                    if attempt < retries:
                        self._sleep(1.5 * (2**attempt))
                        attempt += 1
                        continue
                    raise CrowdAIError(f"CrowdAI geçici olarak kullanılamıyor ({last_error}).")

                if response.status_code >= 400:
                    raise CrowdAIError(f"CrowdAI HTTP {response.status_code}: {response.text[:300]}")

                try:
                    body = response.json()
                    content = body["choices"][0]["message"]["content"]
                except (ValueError, KeyError, IndexError, TypeError) as exc:
                    raise CrowdAIError(f"CrowdAI yanıt biçimi beklenen sözleşmeye uymuyor: {exc}") from exc

                try:
                    data = extract_json_object(content)
                except (ValueError, json.JSONDecodeError) as exc:
                    last_error = f"geçersiz JSON: {exc}"
                    if attempt < retries:
                        messages.append({"role": "assistant", "content": content[:2000]})
                        messages.append(
                            {
                                "role": "user",
                                "content": "Yanıt geçerli bir JSON nesnesi değildi. Yalnızca geçerli JSON nesnesi döndür.",
                            }
                        )
                        payload["messages"] = messages
                        attempt += 1
                        continue
                    raise CrowdAIError(f"CrowdAI geçerli JSON döndürmedi ({last_error}).") from exc

                return CrowdAIResponse(
                    data=data,
                    model=str(body.get("model") or self.settings.crowdai_model),
                    usage=body.get("usage") or {},
                    latency_ms=int((time.perf_counter() - started) * 1000),
                    raw_text=content,
                )

        raise CrowdAIError(f"CrowdAI yanıtı alınamadı ({last_error}).")


_client_singleton: Optional[CrowdAIClient] = None


def get_crowdai_client() -> CrowdAIClient:
    global _client_singleton
    if _client_singleton is None:
        _client_singleton = CrowdAIClient()
    return _client_singleton
