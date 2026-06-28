import json
import os
from typing import List, Dict

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")

def load_config() -> Dict:
    with open(CONFIG_PATH, "r") as f:
        return json.load(f)

def get_cameras(config: Dict) -> List[Dict]:
    return config.get("cameras", [])

def get_pages_count(cameras_count: int, per_page: int = 4) -> int:
    if cameras_count == 0:
        return 1
    return (cameras_count + per_page - 1) // per_page

def build_rtsp_url(base_url: str, username: str, password: str, ip: str, channel: int) -> str:
    return f"rtsp://{username}:{password}@{ip}:554/cam/realmonitor?channel={channel}&subtype=1"
