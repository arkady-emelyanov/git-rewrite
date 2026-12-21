#!/usr/bin/env python3
"""Remove the Signed-off-by lines of replaced authors from a commit message.

Used as the --msg-filter of git filter-branch. Reads the author mapping from
$REWRITE_MAPPING (JSON: {old name: {"name", "email"}}) and the message from
stdin. Works on bytes, so messages in any encoding pass through unchanged.
"""
import json
import os
import re
import sys

with open(os.environ["REWRITE_MAPPING"], encoding="utf-8") as fh:
    names = [re.escape(name.encode()) for name in json.load(fh)]
message = sys.stdin.buffer.read()
if names:
    pattern = rb"^Signed-off-by:[ \t]*(?:" + b"|".join(names) + rb")[ \t]*<[^>\n]*>[ \t]*(?:\n|\Z)"
    message, removed = re.subn(pattern, b"", message, flags=re.MULTILINE | re.IGNORECASE)
    if removed:
        message = message.rstrip(b"\n") + b"\n"
sys.stdout.buffer.write(message)
