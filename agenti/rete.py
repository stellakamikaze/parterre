"""L'unica uscita verso internet di ciò che apre indirizzi scelti da altri: la ricerca sul web dei modelli, i video linkati dalle persone, i feed e le pagine delle fonti (notizie.py).

È un proxy su 127.0.0.1. Risolve il nome, rifiuta ogni indirizzo che non sta su internet (questo Mac, la rete di casa, quella privata di Tailscale) e si collega proprio all'indirizzo controllato: un nome che cambia risposta fra il controllo e la visita non serve a niente.
Senza, WebFetch leggerebbe le pagine dei server di casa, e "facebook.com/flx/warn?u=http://127.0.0.1/..." farebbe aprire a yt-dlp un indirizzo interno.
"""
import http.client
import ipaddress
import select
import socket
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORTE = (80, 443)
FERMO = 120  # secondi di silenzio, poi si chiude
_LUCCHETTO = threading.Lock()
_ACCESO = {}


def di_tutti(ip: str) -> bool:
    """Vero se l'indirizzo sta su internet."""
    x = ipaddress.ip_address(ip.split("%")[0])
    if isinstance(x, ipaddress.IPv6Address):
        if x in ipaddress.ip_network("64:ff9b::/96"):  # un IPv4 scritto in IPv6
            x = ipaddress.ip_address(int(x) & 0xffffffff)
        else:
            x = x.ipv4_mapped or x.sixtofour or x
    return x.is_global and not x.is_multicast


def indirizzi(casa: str, porta: int) -> list:
    """Gli indirizzi di un sito. ValueError se anche uno solo è interno."""
    tutti = [x[4][0] for x in socket.getaddrinfo(casa, porta, type=socket.SOCK_STREAM)]
    if not tutti or not all(map(di_tutti, tutti)):
        raise ValueError("indirizzo non valido")
    return tutti


def collega(casa: str, porta: int) -> socket.socket:
    if porta not in PORTE:
        raise ValueError("porta non permessa")
    ultimo = None
    for ip in indirizzi(casa, porta):
        try:
            return socket.create_connection((ip, porta), timeout=15)
        except OSError as x:
            ultimo = x
    raise ultimo


class _Proxy(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _apre(self, casa, porta):
        try:
            return collega(casa or "", porta or 0)
        except ValueError:
            self.send_error(403, "Solo siti su internet")
        except OSError:
            self.send_error(502, "Il sito non risponde")

    def do_CONNECT(self):
        self.close_connection = True
        try:
            u = urllib.parse.urlsplit("//" + self.path)
            casa, porta = u.hostname, u.port
        except ValueError:
            return self.send_error(400)
        su = self._apre(casa, porta)
        if not su:
            return
        with su:
            self.send_response_only(200, "Connection established")
            self.end_headers()
            su.settimeout(FERMO)
            altro = {self.connection: su, su: self.connection}
            try:
                while pronti := select.select(list(altro), [], [], FERMO)[0]:
                    for s in pronti:
                        dati = s.recv(65536)
                        if not dati:
                            return
                        altro[s].sendall(dati)
            except OSError:
                pass

    def do_GET(self):
        self.close_connection = True
        try:
            u = urllib.parse.urlsplit(self.path)
            casa, porta = u.hostname, u.port or 80
        except ValueError:
            return self.send_error(400)
        if u.scheme != "http":
            return self.send_error(400)
        su = self._apre(casa, porta)
        if not su:
            return
        c = http.client.HTTPConnection(casa, porta, timeout=30)
        c.sock = su
        try:
            t = {k: v for k, v in self.headers.items() if k.lower() not in ("proxy-connection", "connection", "host", "proxy-authorization")}
            c.request(self.command, urllib.parse.urlunsplit(("", "", u.path or "/", u.query, "")), headers={**t, "Host": u.netloc, "Connection": "close"})
            r = c.getresponse()
            self.send_response_only(r.status, r.reason)
            for k, v in r.getheaders():
                if k.lower() not in ("connection", "transfer-encoding", "keep-alive"):
                    self.send_header(k, v)
            self.send_header("Connection", "close")
            self.end_headers()
            while dati := r.read(65536):
                self.wfile.write(dati)
        except (OSError, http.client.HTTPException):
            pass
        finally:
            c.close()

    do_HEAD = do_GET


class _Porta(ThreadingHTTPServer):
    request_queue_size = 128  # di fabbrica 5: i feed arrivano in dodici insieme, e chi trova la coda piena resta fuori


def proxy() -> str:
    """L'indirizzo del proxy, che si accende la prima volta che serve."""
    with _LUCCHETTO:
        if "s" not in _ACCESO:
            s = _Porta(("127.0.0.1", 0), _Proxy)
            s.daemon_threads = True
            threading.Thread(target=s.serve_forever, daemon=True).start()
            _ACCESO["s"] = s
        return f"http://127.0.0.1:{_ACCESO['s'].server_address[1]}"


def ambiente(env: dict) -> dict:
    """Lo stesso ambiente, ma in rete si va solo dal proxy."""
    p = proxy()
    return {**{k: v for k, v in env.items() if k.lower() not in ("no_proxy", "all_proxy")}, "HTTPS_PROXY": p, "HTTP_PROXY": p, "https_proxy": p, "http_proxy": p}
