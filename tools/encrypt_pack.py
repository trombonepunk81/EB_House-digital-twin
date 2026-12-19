#!/usr/bin/env python3
"""Encrypt an update pack for the in-app inbox (Settings > Update packs).

  python3 tools/encrypt_pack.py "<pack.zip>" "<title>" "<summary>" [<id> <key>]

Preferred: run the printed INSERT first with the key generated in the database
(rtrim(translate(encode(extensions.gen_random_bytes(32),'base64'),'+/','-_'),'=')),
read the key back, then run this with that id and key so no key is ever typed in.

Writes packs/<id>.bin (12-byte IV + AES-256-GCM ciphertext) and prints the SQL
row for public.update_packs. The key lives only in that members-only table, so the
file in the public repo is unreadable without signing in to the app.
"""
import base64, json, os, secrets, sys, zipfile
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

src, title, summary = sys.argv[1], sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else '')
data = open(src, 'rb').read()
with zipfile.ZipFile(src) as z:
    m = json.loads(z.read('manifest.json')); assert m.get('pack') == 'eb-twin-update', 'not an update pack'
iv = secrets.token_bytes(12)
if len(sys.argv) > 5: pid, key = sys.argv[4], base64.urlsafe_b64decode(sys.argv[5] + '=' * (-len(sys.argv[5]) % 4))
else: key, pid = secrets.token_bytes(32), secrets.token_urlsafe(9).replace('-', 'x').replace('_', 'y')
assert len(key) == 32
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.path.join(root, 'packs'), exist_ok=True)
out = os.path.join(root, 'packs', pid + '.bin')
open(out, 'wb').write(iv + AESGCM(key).encrypt(iv, data, None))
k = base64.urlsafe_b64encode(key).decode().rstrip('=')
q = lambda s: "'" + s.replace("'", "''") + "'"
print(f"-- wrote {out} ({os.path.getsize(out)//1024} KB)")
print(f"insert into public.update_packs (id, title, url, key, size_kb, summary) values ({q(pid)}, {q(title)}, {q('packs/' + pid + '.bin')}, {q(k)}, {len(data)//1024}, {q(summary)});")
