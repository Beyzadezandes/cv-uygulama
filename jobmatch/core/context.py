"""İstek başına etkin kullanıcı (çok kullanıcılı veri ayrımı).

Depo (``Storage``) kullanıcıya özel tablolarda bu değeri okur; böylece uçların
ve servislerin her çağrıya kullanıcı kimliği taşıması gerekmez.

* HTTP isteklerinde kimlik doğrulama bağımlılığı (``require_user``) değeri ayarlar.
  Her istek kendi bağlamında çalıştığı için değer istekler arasında sızmaz.
* Arka plan işleri (otomatik toplama, e-posta özeti) her kullanıcı için
  ``user_scope(uid)`` ile çalışır.
* Boş değer ("") henüz bir hesaba bağlanmamış eski/tek kullanıcılı veriyi temsil eder;
  ilk geliştirici (admin) hesabı oluşturulunca bu veriler o hesaba aktarılır.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import Iterator

_current_user: ContextVar[str] = ContextVar("jobmatch_current_user", default="")


def current_user_id() -> str:
    return _current_user.get()


def set_current_user(user_id: str) -> Token:
    return _current_user.set(user_id or "")


def reset_current_user(token: Token) -> None:
    _current_user.reset(token)


@contextmanager
def user_scope(user_id: str) -> Iterator[None]:
    token = _current_user.set(user_id or "")
    try:
        yield
    finally:
        _current_user.reset(token)
