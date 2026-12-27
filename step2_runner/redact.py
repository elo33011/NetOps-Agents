"""Strip secrets from device output before it leaves the wrapper.

This is pattern matching, so it can miss vendor syntax it has not seen.
Check the result against your own configs before pointing agents at real devices.
"""
import re

MASK = "<redacted>"
RULES = [
    # keyword followed by a value: keep the keyword, drop the rest of the line
    (re.compile(r"(?im)^(.*?\b(?:password|passphrase|secret|key-string|key|community|authentication-key|"
                r"message-digest-key|authentication|wpa-psk|md5|sha|sha512|priv)\b)[ \t]+\S.*$"), rf"\1 {MASK}"),
    # SNMP trap receivers carry the community without a keyword
    (re.compile(r"(?im)^(\s*snmp-server host \S+) .*$"), rf"\1 {MASK}"),
    (re.compile(r"(://)[^/\s:@]+:[^/\s@]+@"), rf"\1{MASK}@"),
    (re.compile(r"-----BEGIN [^-]+-----.*?-----END [^-]+-----", re.S), MASK),
    # certificate bodies: lines made only of hex groups
    (re.compile(r"(?m)^\s+(?:[0-9A-F]{8}\s+){2,}[0-9A-F]*\s*$\n?"), ""),
]


def redact(text: str) -> str:
    for pattern, replacement in RULES:
        text = pattern.sub(replacement, text)
    return text
