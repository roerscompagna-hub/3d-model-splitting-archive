"""L17 资产库三步上传 · 第 2 步：COS PUT（流式上传真实文件字节）

用法：python l17_put.py l17_tickets_b1.json
tickets JSON 每项：local / remote / size / domain / path / headers / confirm_key / task_id
headers 必须由 tdrive.file_upload 原样返回，不可改写省略。
"""
import json
import os
import ssl
import sys
import urllib.request

ROOT = r"<LOCAL_PATH>\13-绑骨拆分-23件刚性蒙皮"
raw = json.load(open(sys.argv[1], encoding="utf-8"))
if isinstance(raw, dict):
    # 紧凑格式：公共头 + 凭证池，避免把同一份临时凭证重复转录
    common, tokens, domain = raw["common"], raw["tokens"], raw["domain"]
    tickets = []
    for t in raw["tickets"]:
        h = dict(common)
        h["Authorization"] = t["auth"]
        h["x-cos-security-token"] = tokens[t["token"]]
        if t.get("content_type"):
            h["Content-Type"] = t["content_type"]
        tickets.append(dict(local=t["local"], remote=t["remote"], size=t["size"],
                            domain=domain, path=t["path"], headers=h,
                            confirm_key=t["confirm_key"], task_id=t["task_id"]))
else:
    tickets = raw
ctx = ssl.create_default_context()
results = []
for t in tickets:
    local = os.path.join(ROOT, t["local"])
    with open(local, "rb") as f:
        data = f.read()
    assert len(data) == t["size"], f"size mismatch {t['remote']}: {len(data)} vs {t['size']}"
    h = dict(t["headers"])
    h["Content-Length"] = str(len(data))
    url = "https://" + t["domain"] + t["path"]
    req = urllib.request.Request(url, data=data, headers=h, method="PUT")
    with urllib.request.urlopen(req, timeout=180, context=ctx) as resp:
        status = resp.status
        body = resp.read()
    assert status == 200, f"PUT failed {t['remote']}: {status} {body[:300]!r}"
    results.append(dict(remote=t["remote"], size=len(data), status=status))
    print(f"PUT_OK  {status}  {len(data):>10,}  {t['remote']}", flush=True)

out = os.path.splitext(sys.argv[1])[0] + "_put_result.json"
json.dump(results, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("BATCH_PUT_OK", len(results), "->", out)
