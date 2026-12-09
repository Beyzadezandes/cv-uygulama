"""Geliştirici (admin) hesap yönetimi için komut satırı aracı.

Yönetim Paneline yalnızca geliştiriciler erişebilir. Arayüzden kayıt olan herkes
normal kullanıcıdır; geliştirici hesabı bu araçla, uygulamanın kurulu olduğu
bilgisayardan oluşturulur. Parolalar ekranda görünmeden (getpass) sorulur.

Kullanım:
    python -m jobmatch.manage admin-olustur
    python -m jobmatch.manage rol-ver ornek@posta.com admin
    python -m jobmatch.manage parola-sifirla ornek@posta.com
    python -m jobmatch.manage kullanicilar
    python -m jobmatch.manage kurulum-kodu
"""
from __future__ import annotations

import argparse
import getpass
import sys
from typing import List, Optional

from jobmatch.core import auth
from jobmatch.core.config import get_settings
from jobmatch.core.storage import Storage


#: Komutun açtığı veritabanı bağlantıları; komut bitince kapatılır.
_opened: List[Storage] = []


def _storage() -> Storage:
    storage = Storage(get_settings().database_path)
    _opened.append(storage)
    return storage


def _ask_password() -> str:
    first = getpass.getpass("Parola (en az 8 karakter): ")
    second = getpass.getpass("Parola (tekrar): ")
    if first != second:
        raise auth.AuthError("Parolalar eşleşmiyor.")
    auth.validate_password(first)
    return first


def cmd_create_admin(args: argparse.Namespace) -> int:
    storage = _storage()
    email = args.email or input("E-posta: ").strip()
    name = args.name if args.name is not None else input("Ad Soyad (isteğe bağlı): ").strip()
    first_admin = auth.setup_required(storage)
    user = auth.create_user(
        storage, email=email, password=_ask_password(), display_name=name, role=auth.ROLE_ADMIN
    )
    print(f"Geliştirici hesabı oluşturuldu: {user['email']}")
    if first_admin:
        print("Bu hesap uygulamanın sahibi: yönetici başvurularını yalnızca o onaylar.")
        print("Giriş sistemi öncesindeki veriler (Ana CV, başvurular, PDF'ler) bu hesaba aktarıldı.")
    return 0


def cmd_set_role(args: argparse.Namespace) -> int:
    storage = _storage()
    user = storage.get_user_by_email(args.email)
    if user is None:
        raise auth.AuthError("Bu e-postayla kayıtlı kullanıcı yok.")
    if args.role == auth.ROLE_USER and user["role"] == auth.ROLE_ADMIN and storage.count_admins() <= 1:
        raise auth.AuthError("Son geliştirici hesabının rolü düşürülemez.")
    if user.get("is_owner") and args.role == auth.ROLE_USER:
        raise auth.AuthError("Uygulama sahibinin rolü düşürülemez.")
    first_admin = args.role == auth.ROLE_ADMIN and auth.setup_required(storage)
    storage.update_user(user["id"], role=args.role, is_active=1, admin_request="")
    storage.delete_user_sessions(user["id"])
    if first_admin:
        auth._make_owner(storage, user["id"])
        print("Bu hesap uygulamanın sahibi oldu.")
    print(f"{user['email']} rolü: {args.role}. Kullanıcının yeniden giriş yapması gerekir.")
    return 0


def cmd_reset_password(args: argparse.Namespace) -> int:
    storage = _storage()
    user = storage.get_user_by_email(args.email)
    if user is None:
        raise auth.AuthError("Bu e-postayla kayıtlı kullanıcı yok.")
    storage.update_user(user["id"], password_hash=auth.hash_password(_ask_password()))
    storage.delete_user_sessions(user["id"])
    print(f"{user['email']} parolası değiştirildi; açık oturumları kapatıldı.")
    return 0


def cmd_list(_: argparse.Namespace) -> int:
    users = _storage().list_users()
    if not users:
        print("Henüz kullanıcı yok. İlk geliştirici hesabı için: python -m jobmatch.manage admin-olustur")
        return 0
    for user in users:
        state = "etkin" if user["is_active"] else "devre dışı"
        role = "sahip" if user.get("is_owner") else user["role"]
        extra = "  (yönetici başvurusu bekliyor)" if user.get("admin_request") == "pending" else ""
        print(f"{user['email']:<40} {role:<6} {state:<10} {user['display_name']}{extra}")
    return 0


def cmd_setup_code(_: argparse.Namespace) -> int:
    storage = _storage()
    try:
        if not auth.setup_required(storage):
            print("Uygulamanın sahibi zaten belirlenmiş. Yeni yöneticiler başvuru yapar, sahip onaylar.")
            return 0
        code = auth.issue_setup_code(storage)
    finally:
        storage.close()
    print(f"Yönetici kurulum kodu: {code}  ({auth.SETUP_CODE_HOURS} saat geçerli, önceki kodlar geçersiz)")
    print("Giriş ekranı > Yönetici girişi > Yönetici başvurusu formuna girin.")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m jobmatch.manage", description="JobMatch hesap yönetimi")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("admin-olustur", help="Geliştirici (admin) hesabı oluşturur")
    create.add_argument("--email")
    create.add_argument("--name")
    create.set_defaults(func=cmd_create_admin)

    role = sub.add_parser("rol-ver", help="Kayıtlı kullanıcının rolünü değiştirir")
    role.add_argument("email")
    role.add_argument("role", choices=auth.ROLES)
    role.set_defaults(func=cmd_set_role)

    reset = sub.add_parser("parola-sifirla", help="Kullanıcının parolasını değiştirir")
    reset.add_argument("email")
    reset.set_defaults(func=cmd_reset_password)

    listing = sub.add_parser("kullanicilar", help="Kullanıcıları listeler")
    listing.set_defaults(func=cmd_list)

    setup = sub.add_parser("kurulum-kodu", help="İlk yönetici için yeni kurulum kodu üretir")
    setup.set_defaults(func=cmd_setup_code)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except auth.AuthError as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nİptal edildi.", file=sys.stderr)
        return 1
    finally:
        while _opened:
            _opened.pop().close()


if __name__ == "__main__":
    sys.exit(main())
