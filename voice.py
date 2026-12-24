"""Estimate a voice-over locally, or request a paid recording with confirmation."""

import argparse
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE = "https://api.tryleap.ai/v1/"
MODEL = "leap/voice-over@1"


class VoiceError(Exception):
    """A safe message for the terminal."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward a workspace key to a redirect target."""

    def redirect_request(self, *args):
        return None


def request(path, payload=None, *, key=None, token=None):
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    if token:
        headers["Idempotency-Key"] = token
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=body, headers=headers)
    with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as response:
        return json.load(response), response.headers.get("Retry-After")


def estimate(text, model):
    price = model["pricing"]
    options = model["input_schema"]["properties"]
    if (
        model["id"] != MODEL
        or price["unit"] != "character"
        or any(price.get(k) for k in ("minimum", "overrides", "adds"))
    ):
        raise VoiceError("Pricing changed. Check the model before estimating.")
    if not text.strip() or len(text) > options["text"]["maxLength"]:
        raise VoiceError("Check your script length.")
    voices = [v["const"] for v in options["voice"]["oneOf"]]
    return voices, Decimal(price["usd"]) * len(text)


def workspace_key():
    key = os.getenv("LEAP_API_KEY", "").strip()
    if not key:
        raise VoiceError("Set LEAP_API_KEY in your terminal for this option.")
    return key


def quote(payload, key):
    result, _ = request("quotes", payload, key=key)
    cost = result["cost_usd"]
    if result["model"] != MODEL or not re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", cost):
        raise VoiceError("Could not verify this quote.")
    return cost


def save(recording, destination):
    if recording["type"] != "audio" or recording["content_type"] not in (
        "audio/mpeg", "audio/mp3"
    ):
        raise VoiceError("Expected an MP3. Check the output in Leap.")
    url = recording["url"]
    if not url.startswith("https://api.tryleap.ai/files/"):
        raise VoiceError("Unexpected download host. Check the result in Leap.")
    # The signed URL grants access on its own. Never send the workspace key.
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read(32_000_001)
    if not data or len(data) > 32_000_000:
        raise VoiceError("Check the file size and download the recording from Leap.")
    with destination.open("xb") as output:
        output.write(data)
    print("Saved", destination)


def finish(run_id, key, destination):
    if not re.fullmatch(r"gen_[a-zA-Z0-9]{24}", run_id):
        raise VoiceError("Check the generation ID in Leap.")
    print(f"Resume with python3 voice.py --resume {run_id}", flush=True)
    for _ in range(60):
        run, delay = request("generations/" + run_id, key=key)
        if run["id"] != run_id or run["model"] != MODEL:
            raise VoiceError("Unexpected generation. Check this ID in Leap.")
        status = run["status"]
        if status == "succeeded":
            save(run["output"][0], destination)
            return
        if status not in ("queued", "running"):
            raise VoiceError("Run stopped. Check the status in Leap.")
        wait = int(delay or 3)
        if wait > 60:
            break
        time.sleep(max(2, wait))
    raise VoiceError("Polling paused. Resume this ID later without starting a new run.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", type=Path, nargs="?")
    parser.add_argument("--voice", default="Jasper")
    parser.add_argument("--out", type=Path, default=Path("voice.mp3"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quote", action="store_true", help="send text for a free quote")
    mode.add_argument("--generate", action="store_true", help="quote and confirm a paid run")
    mode.add_argument("--resume", metavar="GENERATION_ID", help="read a previous run")
    args = parser.parse_args(argv)
    if (args.generate or args.resume) and args.out.exists():
        raise VoiceError("The output already exists. Choose a new path with --out.")
    if args.resume:
        if args.script is not None:
            parser.error("Resume only needs the generation ID.")
        return finish(args.resume, workspace_key(), args.out)
    if not args.script:
        parser.error("Choose a UTF-8 text file.")
    text = args.script.read_text(encoding="utf-8").strip()
    model, _ = request("public/models/" + MODEL)
    voices, amount = estimate(text, model)
    print("Voices:", ", ".join(voices))
    if args.voice not in voices:
        raise VoiceError("Choose a listed voice.")
    print(f"{len(text)} characters. Estimated cost ${amount:f}.")
    if not args.quote and not args.generate:
        print("Script stayed local. No credits used.")
        return
    key = workspace_key()
    payload = {"model": MODEL, "input": {"text": text, "voice": args.voice}}
    cost = quote(payload, key)
    print(f"Leap quote for {args.voice}: ${cost}")
    if not args.generate:
        return
    if input("Type GENERATE to spend credit: ") != "GENERATE":
        print("No run started.")
        return
    if quote(payload, key) != cost:
        raise VoiceError("Price changed. No run started. Check a new quote.")
    try:
        run, _ = request("generations", payload, key=key, token=str(uuid.uuid4()))
        run_id = run["id"]
    except (OSError, ValueError, KeyError, TypeError):
        print("Check Leap before retrying. A run may exist. Resume it by ID.", file=sys.stderr)
        raise
    finish(run_id, key, args.out)


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as error:
        hint = {
            401: "Check your key.",
            402: "Check your plan and credits.",
            403: "Check your key scopes.",
            429: "Wait before retrying.",
        }.get(error.code, "Check the request and your runs in Leap.")
        sys.exit(f"HTTP {error.code}. {hint}")
    except (KeyboardInterrupt, EOFError):
        sys.exit("Stopped locally. Check Leap for any submitted run.")
    except (OSError, UnicodeError):
        sys.exit("Check the connection and file paths. Resume any submitted run by ID.")
    except (KeyError, IndexError, TypeError, ArithmeticError, ValueError):
        sys.exit("Unexpected response. Check your runs in Leap.")
    except VoiceError as error:
        sys.exit(str(error))
