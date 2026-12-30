#!/usr/bin/env python3
"""Envia URLs de vaga para a Google Indexing API (JobPosting).

Uso:  python3 submit_indexing.py            # envia todas as /vaga/ do sitemap
      python3 submit_indexing.py --limit 50 # envia no maximo N (cota diaria 200)

Chave: /workspace/.keys/sa-produteiros-indexing.json (service account
produteiros-indexing-bot@produteiros-indexing.iam.gserviceaccount.com, que e
owner da propriedade no Search Console). NAO commitar a chave.
"""
import argparse, base64, json, os, subprocess, sys, tempfile, time, urllib.request

KEY = "/workspace/.keys/sa-produteiros-indexing.json"
SITEMAP = "https://weszitu.github.io/produteiros/sitemap.xml"
SCOPE = "https://www.googleapis.com/auth/indexing"


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def access_token():
    k = json.load(open(KEY))
    hdr = b64(json.dumps({"alg": "RS256", "typ": "JWT", "kid": k["private_key_id"]}).encode())
    now = int(time.time())
    clm = b64(json.dumps({
        "iss": k["client_email"], "scope": SCOPE,
        "aud": "https://oauth2.googleapis.com/token",
        "iat": now, "exp": now + 3600,
    }).encode())
    signing = (hdr + "." + clm).encode()
    with tempfile.TemporaryDirectory() as d:
        pem = os.path.join(d, "p.pem"); inp = os.path.join(d, "in"); out = os.path.join(d, "sig")
        open(pem, "w").write(k["private_key"])
        open(inp, "wb").write(signing)
        subprocess.run(["openssl", "dgst", "-sha256", "-sign", pem, "-out", out, inp], check=True)
        sig = b64(open(out, "rb").read())
    jwt = hdr + "." + clm + "." + sig
    data = ("grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer&assertion=" + jwt).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["access_token"]


def urls():
    with urllib.request.urlopen(SITEMAP, timeout=30) as r:
        xml = r.read().decode()
    out = []
    for part in xml.split("<loc>")[1:]:
        u = part.split("</loc>")[0]
        if "/vaga/" in u:
            out.append(u)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--ids", default="", help="msg_ids separados por virgula (ex: 4894,4895)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    todo = urls()[: a.limit]
    if a.ids:
        want = {i.strip() for i in a.ids.split(",") if i.strip()}
        todo = [u for u in todo if any(("-" + w + "/") in u for w in want)]
    print(f"{len(todo)} URLs de vaga para enviar")
    if a.dry_run:
        return
    tok = access_token()
    ok = err = 0
    for u in todo:
        body = json.dumps({"url": u, "type": "URL_UPDATED"}).encode()
        req = urllib.request.Request("https://indexing.googleapis.com/v3/urlNotifications:publish",
                                     data=body, method="POST",
                                     headers={"Authorization": "Bearer " + tok,
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                ok += 1 if r.status == 200 else 0
        except Exception as e:
            err += 1
            print("falhou", u, e)
        time.sleep(0.15)
    print(f"aceitas: {ok} | falhas: {err}")


if __name__ == "__main__":
    main()
