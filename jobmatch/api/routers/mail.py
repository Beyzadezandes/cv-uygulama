"""Kullanıcının kendi e-posta gönderici hesabı (Hesabım › E-posta gönderimi).

Kayıtlı hesap yalnızca bu kullanıcının e-postaları için kullanılır; parola şifreli
saklanır ve yanıtlarda dönmez. Hesap bağlanmazsa uygulama göndericisi kullanılır.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from jobmatch.api.dependencies import get_storage
from jobmatch.automation import mail_sender
from jobmatch.core.models import MailSenderCheck, MailSenderStatus, MailSenderUpdate
from jobmatch.core.storage import Storage

router = APIRouter(prefix="/email-sender", tags=["email-sender"])


@router.get("", response_model=MailSenderStatus, summary="E-postalarımın hangi hesaptan gideceği")
def sender_status(storage: Storage = Depends(get_storage)) -> MailSenderStatus:
    return mail_sender.status(storage)


@router.put("", response_model=MailSenderStatus, summary="Kendi e-posta hesabımı bağlar (önce giriş denenir)")
def save_sender(payload: MailSenderUpdate, storage: Storage = Depends(get_storage)) -> MailSenderStatus:
    try:
        mail_sender.save(storage, mail_sender.USER_KEY, payload)
    except mail_sender.MailSenderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return mail_sender.status(storage)


@router.delete("", response_model=MailSenderStatus, summary="Kendi e-posta hesabımın bağlantısını kaldırır")
def forget_sender(storage: Storage = Depends(get_storage)) -> MailSenderStatus:
    mail_sender.forget(storage, mail_sender.USER_KEY)
    return mail_sender.status(storage)


@router.post("/test", response_model=MailSenderCheck, summary="Kayıtlı hesabın girişini dener (e-posta göndermez)")
def test_sender(storage: Storage = Depends(get_storage)) -> MailSenderCheck:
    ok, message = mail_sender.test(storage, mail_sender.USER_KEY)
    return MailSenderCheck(ok=ok, message=message)
