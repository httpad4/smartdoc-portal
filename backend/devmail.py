"""A throwaway SMTP server for local development.

It lets you try the "Forgot password?" email flow without a real mail provider.
Start it in a second terminal:

    python -m backend.devmail                    # listens on 127.0.0.1:1025
    python -m backend.devmail --port 1025 --save data/mailbox

then point .env at it:

    SMTP_HOST=127.0.0.1
    SMTP_PORT=1025
    SMTP_STARTTLS=false
    SMTP_FROM=smartdoc@localhost

Every accepted message is printed (including the reset link) and, with --save,
written to that folder as a .eml file. Development only: no TLS, no auth, no delivery.
"""
import argparse
import asyncio
import sys
from datetime import datetime
from email import message_from_bytes
from pathlib import Path


def _send(writer, *lines: str) -> None:
    writer.write(("".join(f"{line}\r\n" for line in lines)).encode("utf-8"))


def _store(sender: str, recipients: list[str], data: bytes, out_dir: Path | None) -> None:
    message = message_from_bytes(data)
    print(f"\n[{datetime.now():%H:%M:%S}] mail from {sender or '?'} to {', '.join(recipients) or '?'}")
    print(f"  Subject: {message.get('Subject', '(none)')}")
    body = (message.get_payload(decode=True) or b"").decode("utf-8", "replace")
    for line in body.strip().splitlines():
        print(f"  | {line}")
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        saved = out_dir / f"{datetime.now():%Y%m%d-%H%M%S-%f}.eml"
        saved.write_bytes(data)
        print(f"  saved {saved}")


async def _handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
                  out_dir: Path | None) -> None:
    _send(writer, "220 smartdoc dev mail ready")
    sender, recipients = "", []
    while True:
        raw = await reader.readline()
        if not raw:
            break
        text = raw.decode("utf-8", "replace").rstrip("\r\n")
        verb = text.split(" ", 1)[0].upper()
        if verb in ("EHLO", "HELO"):
            if verb == "EHLO":
                _send(writer, "250-smartdoc dev mail", "250-8BITMIME", "250 OK")
            else:
                _send(writer, "250 OK")
        elif verb == "MAIL":
            sender, recipients = text.partition(":")[2].strip(), []
            _send(writer, "250 OK")
        elif verb == "RCPT":
            recipients.append(text.partition(":")[2].strip())
            _send(writer, "250 OK")
        elif verb == "DATA":
            _send(writer, "354 End data with <CR><LF>.<CR><LF>")
            chunks: list[bytes] = []
            while True:
                line = await reader.readline()
                if not line or line in (b".\r\n", b".\n"):
                    break
                chunks.append(line[1:] if line.startswith(b"..") else line)   # undo dot-stuffing
            _store(sender, recipients, b"".join(chunks), out_dir)
            _send(writer, "250 OK: message accepted")
        elif verb == "RSET":
            sender, recipients = "", []
            _send(writer, "250 OK")
        elif verb == "NOOP":
            _send(writer, "250 OK")
        elif verb == "QUIT":
            _send(writer, "221 Bye")
            break
        else:
            _send(writer, "502 Command not implemented")
    writer.close()
    try:
        await writer.wait_closed()
    except (ConnectionError, OSError):
        pass


async def _serve(host: str, port: int, out_dir: Path | None) -> None:
    server = await asyncio.start_server(lambda r, w: _handle(r, w, out_dir), host, port)
    print(f"dev mail server listening on {host}:{port}  (Ctrl+C to stop)")
    print("set SMTP_HOST/SMTP_PORT in .env, with SMTP_STARTTLS=false")
    async with server:
        await server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Local SMTP catcher for SmartDoc development.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1025)
    parser.add_argument("--save", type=Path, default=None, metavar="DIR",
                        help="also write each message to this folder")
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)     # print each message as it arrives, even when piped
    try:
        asyncio.run(_serve(args.host, args.port, args.save))
    except KeyboardInterrupt:
        print("\nstopped")


if __name__ == "__main__":
    main()
