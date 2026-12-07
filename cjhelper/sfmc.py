"""Read-only client for the Marketing Cloud APIs (spec, "Version 2: structure read from Marketing Cloud").

Only the token request, REST ``GET`` and SOAP ``Retrieve`` are ever sent: the class has no method that writes.
Credentials come from the ``SFMC_*`` environment variables and are never put in a message or a file.
The HTTP layer is a single function (``transport``) so tests can replace it.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from html import escape
from typing import Callable, Iterable, Optional

ENV_VARS = ("SFMC_SUBDOMAIN", "SFMC_CLIENT_ID", "SFMC_CLIENT_SECRET", "SFMC_ACCOUNT_ID")
TIMEOUT = 60
TOKEN_MARGIN = 60           # seconds: a token this close to expiry is renewed first
JOURNEY_PAGE_SIZE = 500
SOAP_NS = "{http://exacttarget.com/wsdl/partnerAPI}"

# (method, url, headers, body) -> (status, body bytes)
Transport = Callable[[str, str, dict, Optional[bytes]], tuple[int, bytes]]


class SfmcError(Exception):
    """A call failed. ``status`` is the HTTP status (0 when the server was not reached); the message is plain words."""

    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status

    @property
    def forbidden(self) -> bool:
        return self.status in (401, 403)


def urllib_transport(method: str, url: str, headers: dict, body: Optional[bytes]) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()
    except (urllib.error.URLError, OSError) as error:
        raise SfmcError(f"Marketing Cloud non risponde ({getattr(error, 'reason', error)}).") from None


@dataclass
class Credentials:
    subdomain: str
    client_id: str
    client_secret: str = field(repr=False)   # never in a message, a log or a file
    account_id: str = ""

    @classmethod
    def from_env(cls, environ: Optional[dict] = None) -> "Credentials":
        env = os.environ if environ is None else environ
        missing = [name for name in ENV_VARS if not str(env.get(name) or "").strip()]
        if missing:
            raise SfmcError("Mancano le variabili d'ambiente per la connessione a Marketing Cloud: "
                            + ", ".join(missing) + ".")
        return cls(*(str(env[name]).strip() for name in ENV_VARS))


def credentials_available(environ: Optional[dict] = None) -> bool:
    env = os.environ if environ is None else environ
    return all(str(env.get(name) or "").strip() for name in ENV_VARS)


class SfmcClient:
    """Token, REST GET and SOAP Retrieve for one business unit (``account_id``)."""

    def __init__(self, credentials: Credentials, transport: Transport = urllib_transport,
                 clock: Callable[[], float] = time.monotonic):
        self.credentials = credentials
        self.transport = transport
        self.clock = clock
        self._token: Optional[str] = None
        self._expires = 0.0
        self.rest_url = ""
        self.soap_url = ""
        self.scopes: list[str] = []

    @property
    def account_id(self) -> str:
        return self.credentials.account_id

    # -- token -------------------------------------------------------------------

    def token(self) -> str:
        if self._token and self.clock() < self._expires - TOKEN_MARGIN:
            return self._token
        creds = self.credentials
        body = json.dumps({"grant_type": "client_credentials", "client_id": creds.client_id,
                           "client_secret": creds.client_secret, "account_id": creds.account_id}).encode()
        url = f"https://{creds.subdomain}.auth.marketingcloudapis.com/v2/token"
        status, data = self.transport("POST", url, {"Content-Type": "application/json"}, body)
        if status != 200:
            raise SfmcError(f"Marketing Cloud ha rifiutato le credenziali (HTTP {status}): controlla subdomain, client "
                            "ID, client secret e MID della business unit.", status)
        answer = _json(data, "token")
        self._token = str(answer.get("access_token") or "")
        if not self._token:
            raise SfmcError("Marketing Cloud non ha restituito un token.")
        self._expires = self.clock() + float(answer.get("expires_in") or 0)
        self.rest_url = str(answer.get("rest_instance_url") or "").rstrip("/")
        self.soap_url = str(answer.get("soap_instance_url") or "").rstrip("/")
        self.scopes = str(answer.get("scope") or "").split()
        return self._token

    # -- REST --------------------------------------------------------------------

    def get(self, path: str, params: Optional[dict] = None) -> dict:
        """``GET`` on the REST endpoint; ``path`` starts with ``/``. Raises SfmcError on any status but 200."""
        token = self.token()
        url = self.rest_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote, safe="$:,")
        status, data = self.transport("GET", url, {"Authorization": f"Bearer {token}"}, None)
        if status != 200:
            raise SfmcError(_rest_error(path, status, data), status)
        return _json(data, path)

    def list_journeys(self) -> list[dict]:
        """The most recent version of every journey of the business unit, sorted by name."""
        items: list[dict] = []
        page = 1
        while True:
            answer = self.get("/interaction/v1/interactions",
                              {"$page": page, "$pageSize": JOURNEY_PAGE_SIZE, "$orderBy": "name ASC"})
            batch = [item for item in answer.get("items") or [] if isinstance(item, dict)]
            items.extend(batch)
            if not batch or len(items) >= int(answer.get("count") or 0):
                break
            page += 1
        items.sort(key=lambda item: (str(item.get("name") or "").lower(), str(item.get("id") or "")))
        return items

    # -- SOAP --------------------------------------------------------------------

    def retrieve(self, object_type: str, properties: Iterable[str], prop: str, operator: str,
                 values: Iterable[str]) -> list[dict]:
        """SOAP ``Retrieve`` with one simple filter (``equals``, ``IN``, ``like``). Results are flat dicts; a
        nested property such as ``SendableSubscriberField.Name`` comes back under that dotted name."""
        values = [str(v) for v in values]
        if not values:
            return []
        value_xml = "".join(f"<Value>{escape(v)}</Value>" for v in values)
        props_xml = "".join(f"<Properties>{escape(p)}</Properties>" for p in properties)
        request = (f"<RetrieveRequest><ObjectType>{escape(object_type)}</ObjectType>{props_xml}"
                   f'<Filter xsi:type="SimpleFilterPart"><Property>{escape(prop)}</Property>'
                   f"<SimpleOperator>{escape(operator)}</SimpleOperator>{value_xml}</Filter></RetrieveRequest>")
        results: list[dict] = []
        while True:
            root = self._soap(request, object_type)
            status = (root.findtext(f".//{SOAP_NS}OverallStatus") or "").strip()
            results.extend(_flat(node) for node in root.iter(f"{SOAP_NS}Results"))
            if status == "MoreDataAvailable":
                request_id = root.findtext(f".//{SOAP_NS}RequestID") or ""
                request = f"<RetrieveRequest><ContinueRequest>{escape(request_id)}</ContinueRequest></RetrieveRequest>"
                continue
            if status != "OK":
                forbidden = "permission" in status.lower()
                raise SfmcError(f"Lettura di {object_type} non riuscita: {status or 'risposta vuota'}.",
                                403 if forbidden else 500)
            return results

    def _soap(self, request: str, object_type: str) -> ET.Element:
        token = self.token()
        envelope = ('<?xml version="1.0" encoding="UTF-8"?>'
                    '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                    f'<s:Header><fueloauth xmlns="http://exacttarget.com">{escape(token)}</fueloauth></s:Header>'
                    '<s:Body><RetrieveRequestMsg xmlns="http://exacttarget.com/wsdl/partnerAPI">'
                    f"{request}</RetrieveRequestMsg></s:Body></s:Envelope>")
        status, data = self.transport("POST", self.soap_url + "/Service.asmx",
                                      {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": "Retrieve"},
                                      envelope.encode("utf-8"))
        if status != 200:
            raise SfmcError(f"Lettura di {object_type} non riuscita (HTTP {status}).", status)
        try:
            return ET.fromstring(data)
        except ET.ParseError:
            raise SfmcError(f"Lettura di {object_type}: la risposta non è XML valido.") from None


def _flat(node: ET.Element, prefix: str = "") -> dict:
    out: dict = {}
    for child in node:
        tag = child.tag.split("}")[-1]
        if tag == "PartnerKey":
            continue
        if len(child):
            out.update(_flat(child, f"{prefix}{tag}."))
        else:
            out[f"{prefix}{tag}"] = child.text
    return out


def _json(data: bytes, what: str) -> dict:
    try:
        value = json.loads(data.decode("utf-8-sig") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise SfmcError(f"Marketing Cloud ha risposto con un testo che non è JSON ({what}).") from None
    if not isinstance(value, dict):
        raise SfmcError(f"Marketing Cloud ha risposto con un JSON inatteso ({what}).")
    return value


def _rest_error(path: str, status: int, data: bytes) -> str:
    detail = ""
    try:
        detail = str(json.loads(data.decode("utf-8", "replace")).get("message") or "")
    except (ValueError, AttributeError):
        pass
    if status in (401, 403):
        return f"Permessi insufficienti per leggere {path} (HTTP {status})."
    if status == 404:
        return f"{path} non esiste in questa business unit (HTTP 404)."
    return f"Lettura di {path} non riuscita (HTTP {status}{': ' + detail[:200] if detail else ''})."
