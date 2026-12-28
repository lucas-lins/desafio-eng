import json
import os
from http.client import IncompleteRead
from pathlib import Path
from time import sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, build_opener

from dotenv import dotenv_values


SITE = "https://desafioti.engeconsult.com.br"
class DownloadError(Exception):
    """Erro ao baixar"""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):

        return None


def credentials():
    path = Path(__file__).resolve().parents[1] / ".env"
    env = dotenv_values(path, interpolate=False)
    user = os.getenv("ENGECONSULT_USER", env.get("ENGECONSULT_USER"))
    password = os.getenv("ENGECONSULT_PASSWORD", env.get("ENGECONSULT_PASSWORD"))
    if not user or not user.strip() or not password or not password.strip():
        raise DownloadError("Configure ENGECONSULT_USER e ENGECONSULT_PASSWORD.")
    return urlencode({"username": user, "password": password}).encode()


def request(session, route, data=None, attempts=3):
    for attempt in range(attempts):
        try:
            with session.open(SITE + route, data=data, timeout=15) as response:
                return response.read()
        except HTTPError as exc:
            exc.close()
            if exc.code < 500:
                raise DownloadError("A plataforma recusou a solicitação.") from None
        except (OSError, IncompleteRead):
            pass
        if attempt + 1 < attempts:
            sleep(1)
    raise DownloadError("Plataforma indisponível. Tente novamente mais tarde.")


def download_excel() -> bytes:
    session = build_opener(NoRedirect(), HTTPCookieProcessor())
    try:
        login = json.loads(request(session, "/login", credentials()))
    except (ValueError, RecursionError):
        raise DownloadError("Resposta de autenticação inválida.") from None
    if not isinstance(login, dict) or login.get("success") is not True:
        raise DownloadError("A plataforma recusou a autenticação.")
    try:
        return request(session, "/download")
    finally:
        try:
            request(session, "/logout", b"", attempts=1)
        except DownloadError:

            pass
