"""İlan metnini Türkçeye çevirir (yapılandırılmış dil modeliyle; ör. yerel Ollama).

Çeviri ilanın üzerinde saklanır: aynı ilan ikinci kez çevrilmez.
"""
from __future__ import annotations

from typing import Optional, Tuple

from jobmatch.core.models import JobPosting
from jobmatch.integrations.crowdai import CrowdAIClient, CrowdAIError, get_crowdai_client

#: Çok uzun ilanlarda modele gönderilen kısım (hız; ilanın özü ilk bölümdedir).
TRANSLATE_CHAR_LIMIT = 6000

TRANSLATE_SYSTEM_PROMPT = """Sen profesyonel bir çevirmensin. Verilen iş ilanını akıcı ve doğal Türkçeye çevir.
Kurallar:
- Anlamı birebir koru; ekleme, çıkarma veya yorum yapma.
- Teknoloji, ürün ve şirket adlarını (Python, React, AWS, şirket adı) çevirme.
- Madde işaretlerini ve paragraf düzenini koru; düz metin kullan.
Yalnızca şu JSON nesnesini döndür: {"title": "çevrilmiş başlık", "description": "çevrilmiş ilan metni"}"""


def translate_job(job: JobPosting, client: Optional[CrowdAIClient] = None) -> Tuple[str, str]:
    """(başlık, açıklama) Türkçe çevirisini döndürür; dil modeli yoksa CrowdAINotConfigured."""
    from jobmatch.sources.api_sources import html_to_text

    client = client or get_crowdai_client()
    text = html_to_text(job.description or "")
    truncated = len(text) > TRANSLATE_CHAR_LIMIT
    if truncated:
        text = text[:TRANSLATE_CHAR_LIMIT]
    prompt = f"BAŞLIK:\n{job.title}\n\nİLAN METNİ:\n{text}"
    response = client.chat_json(TRANSLATE_SYSTEM_PROMPT, prompt, max_tokens=3000)
    title = str(response.data.get("title") or "").strip()
    description = str(response.data.get("description") or "").strip()
    if not description:
        raise CrowdAIError("Dil modeli boş çeviri döndürdü.")
    if truncated:
        description += "\n\n(İlanın devamı çevrilmedi; tamamı için orijinal metne bakın.)"
    return title or job.title, description
