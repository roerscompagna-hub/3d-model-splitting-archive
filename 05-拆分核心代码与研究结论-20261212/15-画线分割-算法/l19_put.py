"""L19 资产库三步上传 · 第 2 步：COS PUT（流式上传真实文件字节）
复用 L17 验证过的 urllib 直传逻辑。凭证来自 file_upload 返回，原样使用，不改写。
"""
import json
import os
import ssl
import urllib.request

ROOT = r"<LOCAL_PATH>\15-新模型画线分割链路"

TICKETS = [
    {
        "local": "L19-新模型画线分割链路说明.md",
        "remote": "L19-新模型画线分割链路说明.md",
        "size": 15947,
        "domain": "smhwb-gz-002.data-tencentsmh.com",
        "path": "/smh2mf8nq7i9cemv/AAAAAAAAAAAAAAquGxmrY7NK83f1cDqW66557b875af87e7800065fe3e9c8dc85.md",
        "confirm_key": "66557b875af87e7800065fe3e9c8dc85",
        "task_id": "drivetask2_79887a376e9542bd9f9930867001a03d",
        "headers": {
            "Authorization": "<COS_AUTH_STAMP>&q-url-param-list=",
            "Cache-Control": "max-age=31104000",
            "Content-Type": "text/markdown",
            "x-cos-acl": "default",
            "x-cos-crc32c-flag": "cosn",
            "x-cos-security-token": "<COS_SECURITY_TOKEN>",
            "x-cos-storage-class": "INTELLIGENT_TIERING"
        }
    },
    {
        "local": "L19-链路与证据信息图.png",
        "remote": "L19-链路与证据信息图.png",
        "size": 627929,
        "domain": "smhwb-gz-002.data-tencentsmh.com",
        "path": "/smh2mf8nq7i9cemv/AAAAAAAAAAAAAAquGxmrY7NK83f1cDqWd95efef6c802c5f900065fe3e9d9d1d0.png",
        "confirm_key": "d95efef6c802c5f900065fe3e9d9d1d0",
        "task_id": "drivetask2_735a00be81304805843644adf6652193",
        "headers": {
            "Authorization": "<COS_AUTH_STAMP>&q-url-param-list=",
            "Cache-Control": "max-age=31104000",
            "Content-Type": "image/png",
            "x-cos-acl": "default",
            "x-cos-crc32c-flag": "cosn",
            "x-cos-security-token": "<COS_SECURITY_TOKEN>",
            "x-cos-storage-class": "INTELLIGENT_TIERING"
        }
    },
    {
        "local": "L19-切割前后可见对照.png",
        "remote": "L19-切割前后可见对照.png",
        "size": 457596,
        "domain": "smhwb-gz-002.data-tencentsmh.com",
        "path": "/smh2mf8nq7i9cemv/AAAAAAAAAAAAAAquGxmrY7NK83f1cDqW2f85bca6bc4de17100065fe3e9e4e73f.png",
        "confirm_key": "2f85bca6bc4de17100065fe3e9e4e73f",
        "task_id": "drivetask2_e4b74349b9bc4c889f2d7fba5a33c41c",
        "headers": {
            "Authorization": "<COS_AUTH_STAMP>&q-url-param-list=",
            "Cache-Control": "max-age=31104000",
            "Content-Type": "image/png",
            "x-cos-acl": "default",
            "x-cos-crc32c-flag": "cosn",
            "x-cos-security-token": "<COS_SECURITY_TOKEN>",
            "x-cos-storage-class": "INTELLIGENT_TIERING"
        }
    },
    {
        "local": "L19-复验数据（20份JSON）.zip",
        "remote": "L19-复验数据（20份JSON）.zip",
        "size": 20937,
        "domain": "smhwb-gz-002.data-tencentsmh.com",
        "path": "/smh2mf8nq7i9cemv/AAAAAAAAAAAAAAquGxmrY7NK83f1cDqWe95a5f766d6147e800065fe3e9f0f74c.zip",
        "confirm_key": "e95a5f766d6147e800065fe3e9f0f74c",
        "task_id": "drivetask2_b62b5a11373f473c932d64a4aa909154",
        "headers": {
            "Authorization": "<COS_AUTH_STAMP>&q-url-param-list=",
            "Cache-Control": "max-age=31104000",
            "Content-Type": "application/zip",
            "x-cos-acl": "default",
            "x-cos-crc32c-flag": "cosn",
            "x-cos-security-token": "<COS_SECURITY_TOKEN>",
            "x-cos-storage-class": "INTELLIGENT_TIERING"
        }
    }
]

ctx = ssl.create_default_context()
results = []
for t in TICKETS:
    local = os.path.join(ROOT, t["local"])
    with open(local, "rb") as f:
        data = f.read()
    assert len(data) == t["size"], f"size mismatch {t['remote']}: {len(data)} vs {t['size']}"
    h = dict(t["headers"])
    h["Content-Length"] = str(len(data))
    url = "https://" + t["domain"] + t["path"]
    req = urllib.request.Request(url, data=data, headers=h, method="PUT")
    try:
        with urllib.request.urlopen(req, timeout=300, context=ctx) as resp:
            status = resp.status
            body = resp.read()
        assert status == 200, f"PUT failed {t['remote']}: {status} {body[:300]!r}"
        results.append(dict(remote=t["remote"], size=len(data), status=status,
                            confirm_key=t["confirm_key"], task_id=t["task_id"]))
        print(f"PUT_OK  {status}  {len(data):>10,}  {t['remote']}", flush=True)
    except Exception as e:
        print(f"PUT_FAIL {t['remote']}: {e!r}", flush=True)
        raise

json.dump(results, open(os.path.join(ROOT, "l19_put_result.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("BATCH_PUT_DONE", len(results))
