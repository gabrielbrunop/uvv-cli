"""HTTP adapter for the UVV Hercules student portal and Moodle AVA."""

import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import cast
from urllib.parse import urljoin

import httpx

from uvv_cli.kernel.errors import (
    AuthError,
    MoodleError,
    NetworkError,
    ParseError,
    PortalError,
    StorageError,
)
from uvv_cli.kernel.ids import MoodleToken
from uvv_cli.kernel.moodle import MoodleSession
from uvv_cli.kernel.sync import Credentials, DownloadedFile

_SESSKEY_RE = re.compile(r'"sesskey"\s*:\s*"([^"]+)"')
_USER_ID_RE = re.compile(r'"userId"\s*:\s*(\d+)|data-userid="(\d+)"')
_LOGIN_FORM_MARKER = 'class="form-login portal-login-form"'


@dataclass(slots=True)
class _SessionBox:
    """Mutable transport state kept private inside the HTTP adapter."""

    client: httpx.Client
    portal_base: str
    moodle_base: str
    credentials: Credentials
    enrollment_id: str | None
    authenticated: bool = False


def _is_login_page(html: str) -> bool:
    return _LOGIN_FORM_MARKER in html or 'name="Matricula"' in html


def _authenticate(box: _SessionBox) -> PortalError | None:
    login_url = f"{box.portal_base}/"

    try:
        box.client.get(login_url)
        response = box.client.post(
            login_url,
            data={"Matricula": box.credentials.matricula, "Password": box.credentials.password},
        )
    except httpx.HTTPError as exc:
        return NetworkError(url=login_url, status=None, message=str(exc))

    if response.status_code >= 400:
        return NetworkError(
            url=str(response.url),
            status=response.status_code,
            message="Portal login request returned an HTTP error.",
        )

    if _is_login_page(response.text):
        return AuthError("Portal rejected the provided matricula or password.")

    if box.enrollment_id:
        switch_url = f"{box.portal_base}/Aluno/MinhasTurmas/"
        try:
            switch_resp = box.client.get(switch_url, params={"scid": box.enrollment_id})
        except httpx.HTTPError as exc:
            return NetworkError(url=switch_url, status=None, message=str(exc))

        if switch_resp.status_code >= 400:
            return NetworkError(
                url=str(switch_resp.url),
                status=switch_resp.status_code,
                message="Failed to switch active enrollment.",
            )

    box.authenticated = True
    return None


def _ensure_auth(box: _SessionBox) -> PortalError | None:
    if box.authenticated:
        return None
    return _authenticate(box)


def _portal_get(
    box: _SessionBox,
    path_or_url: str,
    params: dict[str, str] | None = None,
) -> str | PortalError:
    auth_err = _ensure_auth(box)
    if isinstance(auth_err, (AuthError, NetworkError, ParseError)):
        return auth_err

    url = (
        path_or_url
        if path_or_url.startswith("http")
        else urljoin(f"{box.portal_base}/", path_or_url.lstrip("/"))
    )

    try:
        response = box.client.get(url, params=params)
    except httpx.HTTPError as exc:
        return NetworkError(url=url, status=None, message=str(exc))

    # Re-authenticate once when an idle ASP.NET session redirects back to login.
    if _is_login_page(response.text):
        box.authenticated = False
        retry_auth = _authenticate(box)
        if isinstance(retry_auth, (AuthError, NetworkError, ParseError)):
            return retry_auth

        try:
            response = box.client.get(url, params=params)
        except httpx.HTTPError as exc:
            return NetworkError(url=url, status=None, message=str(exc))

        if _is_login_page(response.text):
            return AuthError("Portal session expired and re-authentication did not hold.")

    if response.status_code >= 400:
        return NetworkError(
            url=str(response.url),
            status=response.status_code,
            message=f"Portal returned HTTP {response.status_code}.",
        )

    return response.text


def _portal_get_bytes(
    box: _SessionBox,
    path_or_url: str,
    params: dict[str, str] | None = None,
) -> bytes | PortalError:
    auth_err = _ensure_auth(box)
    if isinstance(auth_err, (AuthError, NetworkError, ParseError)):
        return auth_err

    url = (
        path_or_url
        if path_or_url.startswith("http")
        else urljoin(f"{box.portal_base}/", path_or_url.lstrip("/"))
    )

    try:
        response = box.client.get(url, params=params)
    except httpx.HTTPError as exc:
        return NetworkError(url=url, status=None, message=str(exc))

    if response.status_code >= 400:
        return NetworkError(
            url=str(response.url),
            status=response.status_code,
            message=f"Portal returned HTTP {response.status_code}.",
        )

    return response.content


def _portal_post_json(
    box: _SessionBox,
    path_or_url: str,
    payload: dict[str, object],
) -> str | PortalError:
    auth_err = _ensure_auth(box)
    if isinstance(auth_err, (AuthError, NetworkError, ParseError)):
        return auth_err

    url = (
        path_or_url
        if path_or_url.startswith("http")
        else urljoin(f"{box.portal_base}/", path_or_url.lstrip("/"))
    )

    try:
        response = box.client.post(url, json=payload)
    except httpx.HTTPError as exc:
        return NetworkError(url=url, status=None, message=str(exc))

    if response.status_code >= 400:
        return NetworkError(
            url=str(response.url),
            status=response.status_code,
            message=f"Portal POST returned HTTP {response.status_code}.",
        )

    return response.text


def _portal_post_form(
    box: _SessionBox,
    path_or_url: str,
    form_data: dict[str, str],
) -> str | PortalError:
    auth_err = _ensure_auth(box)
    if isinstance(auth_err, (AuthError, NetworkError, ParseError)):
        return auth_err

    url = (
        path_or_url
        if path_or_url.startswith("http")
        else urljoin(f"{box.portal_base}/", path_or_url.lstrip("/"))
    )

    try:
        response = box.client.post(url, data=form_data)
    except httpx.HTTPError as exc:
        return NetworkError(url=url, status=None, message=str(exc))

    if response.status_code >= 400:
        return NetworkError(
            url=str(response.url),
            status=response.status_code,
            message=f"Portal POST returned HTTP {response.status_code}.",
        )

    return response.text


def _moodle_establish(
    box: _SessionBox,
    token_param: MoodleToken,
    moodle_login_url: str,
) -> MoodleSession | MoodleError:
    token_raw = _portal_get(box, "/AcessoMoodle/GetToken/", {"parametros": str(token_param)})
    if isinstance(token_raw, (AuthError, NetworkError, ParseError)):
        return token_raw

    sso_token = token_raw.strip().strip('"')
    if not sso_token:
        return AuthError("Portal returned an empty Moodle SSO token.")

    target_url = moodle_login_url or f"{box.moodle_base}/login/index.php"

    try:
        response = box.client.get(target_url, params={"token": sso_token})
    except httpx.HTTPError as exc:
        return NetworkError(url=target_url, status=None, message=str(exc))

    if response.status_code >= 400:
        return NetworkError(
            url=str(response.url),
            status=response.status_code,
            message="Moodle SSO login returned an HTTP error.",
        )

    match = _SESSKEY_RE.search(response.text)
    if match is None:
        return ParseError(
            source=str(response.url),
            message="Moodle sesskey not found after SSO login.",
        )

    uid_match = _USER_ID_RE.search(response.text)
    user_id = int(uid_match.group(1) or uid_match.group(2)) if uid_match is not None else 0
    return MoodleSession(sesskey=match.group(1), user_id=user_id)


def _moodle_ajax(
    box: _SessionBox,
    sesskey: str,
    methodname: str,
    args: dict[str, object],
) -> object | MoodleError:
    url = f"{box.moodle_base}/lib/ajax/service.php"
    payload = [{"index": 0, "methodname": methodname, "args": args}]

    try:
        response = box.client.post(url, params={"sesskey": sesskey}, json=payload)
    except httpx.HTTPError as exc:
        return NetworkError(url=url, status=None, message=str(exc))

    if response.status_code >= 400:
        return NetworkError(
            url=str(response.url),
            status=response.status_code,
            message=f"Moodle AJAX {methodname} returned HTTP {response.status_code}.",
        )

    try:
        raw_json = cast(object, response.json())
    except ValueError as exc:
        return ParseError(source=methodname, message=f"Invalid JSON from Moodle AJAX: {exc}")

    if not isinstance(raw_json, list) or not raw_json:
        return ParseError(source=methodname, message="Expected non-empty JSON list from Moodle.")

    first = cast(object, raw_json[0])
    if not isinstance(first, dict):
        return ParseError(source=methodname, message="Expected JSON object in Moodle response.")

    first_dict = cast(dict[str, object], first)
    if first_dict.get("error"):
        exc_obj = first_dict.get("exception")
        if isinstance(exc_obj, dict):
            exc_dict = cast(dict[str, object], exc_obj)
            msg = str(exc_dict.get("message") or exc_dict.get("errorcode") or "Unknown error")
        else:
            msg = str(exc_obj)
        return ParseError(source=methodname, message=f"Moodle AJAX error: {msg}")

    return first_dict.get("data")


def _moodle_get(box: _SessionBox, path_or_url: str) -> str | MoodleError:
    url = (
        path_or_url
        if path_or_url.startswith("http")
        else urljoin(f"{box.moodle_base}/", path_or_url.lstrip("/"))
    )

    try:
        response = box.client.get(url)
    except httpx.HTTPError as exc:
        return NetworkError(url=url, status=None, message=str(exc))

    if response.status_code >= 400:
        return NetworkError(
            url=str(response.url),
            status=response.status_code,
            message=f"Moodle returned HTTP {response.status_code}.",
        )

    return response.text


def _download_file(
    box: _SessionBox,
    url: str,
    dest_path: str,
) -> DownloadedFile | PortalError | StorageError:
    auth_err = _ensure_auth(box)
    if isinstance(auth_err, (AuthError, NetworkError, ParseError)):
        return auth_err

    resolved_url = (
        url if url.startswith("http") else urljoin(f"{box.portal_base}/", url.lstrip("/"))
    )

    try:
        response = box.client.get(resolved_url)
    except httpx.HTTPError as exc:
        return NetworkError(url=resolved_url, status=None, message=str(exc))

    if response.status_code >= 400:
        return NetworkError(
            url=str(response.url),
            status=response.status_code,
            message=f"Download returned HTTP {response.status_code}.",
        )

    target = Path(dest_path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            tmp.write(response.content)
            tmp_path = Path(tmp.name)
        tmp_path.replace(target)
    except OSError as exc:
        return StorageError(path=str(target), message=str(exc))

    content_type = response.headers.get("content-type", "application/octet-stream")
    return DownloadedFile(
        url=str(response.url),
        path=str(target),
        size_bytes=len(response.content),
        content_type=content_type,
    )


@dataclass(frozen=True, slots=True)
class HttpAdapters:
    """Bound HTTP I/O functions sharing one cookie jar and connection pool."""

    portal_get: Callable[[str, dict[str, str] | None], str | PortalError]
    portal_get_bytes: Callable[[str, dict[str, str] | None], bytes | PortalError]
    portal_post_json: Callable[[str, dict[str, object]], str | PortalError]
    portal_post_form: Callable[[str, dict[str, str]], str | PortalError]
    moodle_establish: Callable[[MoodleToken, str], MoodleSession | MoodleError]
    moodle_ajax: Callable[[str, str, dict[str, object]], object | MoodleError]
    moodle_get: Callable[[str], str | MoodleError]
    download_file: Callable[[str, str], DownloadedFile | PortalError | StorageError]
    close: Callable[[], None]


def build_http_adapters(
    portal_base: str,
    moodle_base: str,
    credentials: Credentials,
    enrollment_id: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> HttpAdapters:
    """Create bound HTTP functions sharing one authenticated httpx.Client."""
    client = httpx.Client(
        follow_redirects=True,
        timeout=30.0,
        headers={"User-Agent": "uvv-cli/0.1 (+https://github.com/gabrielbrunop/uvv-cli)"},
        transport=transport,
    )
    box = _SessionBox(
        client=client,
        portal_base=portal_base,
        moodle_base=moodle_base,
        credentials=credentials,
        enrollment_id=enrollment_id,
    )

    return HttpAdapters(
        portal_get=partial(_portal_get, box),
        portal_get_bytes=partial(_portal_get_bytes, box),
        portal_post_json=partial(_portal_post_json, box),
        portal_post_form=partial(_portal_post_form, box),
        moodle_establish=partial(_moodle_establish, box),
        moodle_ajax=partial(_moodle_ajax, box),
        moodle_get=partial(_moodle_get, box),
        download_file=partial(_download_file, box),
        close=client.close,
    )
