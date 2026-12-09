"""Verify webhook HTTPS without disabling certificate or hostname checks."""

import argparse
import os
import socket
import ssl


def verify(host: str, connect_host: str, port: int, ca_file: str) -> None:
    context = ssl.create_default_context(cafile=ca_file)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    with socket.create_connection((connect_host, port), timeout=5) as connection:
        with context.wrap_socket(connection, server_hostname=host) as secured:
            secured.sendall(f"GET /healthz HTTP/1.0\r\nHost: {host}\r\n\r\n".encode("ascii"))
            with secured.makefile("rb") as stream:
                status = stream.readline(512).split()
            if len(status) < 2 or status[1] != b"200":
                raise RuntimeError("Webhook HTTPS health check did not return 200")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default=os.environ.get("TLS_SERVICE_DNS"))
    parser.add_argument("--connect-host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--ca-file", default="/tls/ca.crt")
    args = parser.parse_args()
    if not args.host:
        parser.error("Service DNS hostname is required")
    verify(args.host, args.connect_host, args.port, args.ca_file)
