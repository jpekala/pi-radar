"""HTTP authority policy for the IPv4 dashboard and its local setup listener."""
import re


def authority(host, port):
    return host if port == 80 else f"{host}:{port}"


def configured(origin, port):
    if origin is None:
        return None
    match = re.fullmatch(r"http://([A-Za-z0-9.-]{1,253})(?::([0-9]{1,5}))?", origin)
    if not match:
        raise ValueError
    host, number = match.groups()
    if int(number or "80") != port or not 1 <= port <= 65535:
        raise ValueError
    labels = host.split(".")
    if any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", x)
           for x in labels):
        raise ValueError
    return authority(host.lower(), port)


def allowed(headers, endpoint, custom, admin):
    host, port = endpoint[:2]
    values = headers.get_all("Host", [])
    if len(values) != 1 or not values[0].isascii():
        return False
    value = values[0].lower()
    if admin:
        return host == "127.0.0.1" and value == authority("127.0.0.1", port)
    return (value == authority(host, port) or value == custom or
            (host == "127.0.0.1" and value == authority("localhost", port)))


def same_origin(headers):
    return headers.get_all("Origin", []) == ["http://" + headers["Host"].lower()]
