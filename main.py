import bpy
import os
import re
import json
import urllib.request
import time
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# ==================== 1. 核心設定區 ====================

COOKIE = ""


# [視覺調整]
TEXT_CONFIG = {
    "font_path": "ARIAL.TTF",      
    "watermark": {
        "size": 100, "color": (0, 0, 0), "margin": (50, 50)
    },
    "code": {
        "size": 140, "color": (0, 0, 0), "pos": (100, 150)
    },
    "price": {
        "size": 60, "color": (50, 50, 50), "offset_y": 150
    }
}

# 路徑設定
PROJECT_ROOT = Path.cwd()
BLEND_FILE   = os.path.join(PROJECT_ROOT, "blend_files", "R6_Rig.blend")
SAVE_DIR     = os.path.join(PROJECT_ROOT, "clothes")
INPUT_FILE   = os.path.join(PROJECT_ROOT, "input.txt")
OUTPUT_DIR   = os.path.join(PROJECT_ROOT, "output")

HEADERS = {"User-Agent": "Mozilla/5.0", "Cookie": f".ROBLOSECURITY={COOKIE}"}

# ==================== 2. Helper: ID 提取器 ====================

def extract_id(text):
    """ 從網址或字串中提取純數字 ID """
    match = re.search(r'\d+', str(text))
    return match.group() if match else None

# ==================== 3. Roblox API ====================

def get_asset_info(asset_id):
    print(f"Info: {asset_id}...")
    url = f"https://economy.roblox.com/v2/assets/{asset_id}/details"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req) as res:
            data = json.loads(res.read().decode('utf-8'))
        creator = data.get('Creator', {}).get('Name') or data.get('creator', {}).get('name') or "Unknown"
        price = data.get('PriceInRobux')
        price = int(price) if price else 0
        return {"creator": creator, "price": price}
    except:
        return {"creator": "Unknown", "price": 0}

# ==================== 4. 下載模組 (含快取) ====================

def download_asset(asset_id, suffix=""):
    os.makedirs(SAVE_DIR, exist_ok=True)
    save_path = os.path.join(SAVE_DIR, f"{asset_id}{suffix}.png")
    
    # [新功能] 檢查檔案是否存在 (Cache)
    if os.path.exists(save_path):
        print(f"Cache Hit: {save_path}")
        return save_path

    print(f"Downloading: {asset_id}...")
    current_id = asset_id
    
    for attempt in range(5):
        url = f"https://assetdelivery.roblox.com/v1/asset/?id={current_id}"
        req = urllib.request.Request(url, headers=HEADERS)
        try:
            data = urllib.request.urlopen(req).read()
        except Exception as e:
            print(f"Wait 10s... ({e})")
            time.sleep(100)
            continue

        if data.startswith(b'\x89PNG'):
            with open(save_path, "wb") as f: f.write(data)
            return save_path
        
        try:
            text = data.decode('utf-8', errors='ignore')
            match = re.search(r'<url>.*id=(\d+).*</url>', text, re.IGNORECASE)
            if match and match.group(1) != current_id:
                current_id = match.group(1)
                continue 
        except: pass
            
    print(f"!!! Failed: {asset_id}")
    return None

# ==================== 5. 圖片處理 ====================

def combine_clothing_torso(shirt_path, pants_path, output_name):
    if not shirt_path or not pants_path: return shirt_path
    print("Merging Textures...")
    
    img_s = Image.open(shirt_path).convert("RGBA")
    img_p = Image.open(pants_path).convert("RGBA")
    if img_p.size != img_s.size: img_p = img_p.resize(img_s.size)

    w, h = img_s.size
    cutoff = int(h * 0.52)
    box = (0, 0, w, cutoff)

    torso_merged = Image.new("RGBA", (w, cutoff))
    torso_merged.paste(img_p.crop(box), (0, 0))
    torso_merged.paste(img_s.crop(box), (0, 0), img_s.crop(box))

    final_img = img_s.copy()
    final_img.paste(torso_merged, box)
    
    # 使用 output_name 避免檔名衝突
    save_path = os.path.join(SAVE_DIR, f"combined_{output_name}.png")
    final_img.save(save_path)
    return save_path

def get_font(size):
    try: return ImageFont.truetype(TEXT_CONFIG["font_path"], size)
    except: return ImageFont.load_default()

def process_text_overlay(image_path, creator_name, total_price, code_text):
    if not os.path.exists(image_path): return
    print("Applying Text...")
    img = Image.open(image_path)
    draw = ImageDraw.Draw(img)
    w, h = img.size

    # 1. 浮水印 (左下角 - 依照你喜歡的 lb 錨點)
    cfg_w = TEXT_CONFIG["watermark"]
    font_w = get_font(cfg_w["size"])
    x_w = cfg_w["margin"][0]
    y_w = h - cfg_w["margin"][1]
    draw.text((x_w, y_w), f"@{creator_name}", font=font_w, fill=cfg_w["color"], anchor="lb")

    # 2. Code
    cfg_c = TEXT_CONFIG["code"]
    font_c = get_font(cfg_c["size"])
    draw.text(cfg_c["pos"], code_text, font=font_c, fill=cfg_c["color"])

    # 3. Price
    cfg_p = TEXT_CONFIG["price"]
    font_p = get_font(cfg_p["size"])
    px = cfg_c["pos"][0]
    py = cfg_c["pos"][1] + cfg_p["offset_y"]
    draw.text((px, py), f"{total_price} RB$", font=font_p, fill=cfg_p["color"])

    img.save(image_path)

# ==================== 6. Blender 核心 ====================

def run_blender(shirt_tex, pants_tex, output_file):
    print("Rendering...")
    bpy.ops.wm.open_mainfile(filepath=BLEND_FILE)
    
    if shirt_tex:
        node = bpy.data.materials["tex_Shirt"].node_tree.nodes["Image Texture"]
        img = bpy.data.images.load(shirt_tex)
        img.alpha_mode = 'STRAIGHT'
        node.image = img

    if pants_tex:
        node = bpy.data.materials["tex_Pants"].node_tree.nodes["Image Texture"]
        img = bpy.data.images.load(pants_tex)
        img.alpha_mode = 'STRAIGHT'
        node.image = img

    obj = bpy.data.objects["Body"]
    if "Hide_Head" not in obj.modifiers:
        mod = obj.modifiers.new(name="Hide_Head", type='MASK')
        mod.vertex_group = "Head"
        mod.invert_vertex_group = True

    if not os.path.exists(os.path.dirname(output_file)): os.makedirs(os.path.dirname(output_file))
    bpy.context.scene.render.filepath = output_file
    bpy.ops.render.render(write_still=True)

# ==================== 7. 單一任務流程 ====================

def process_single_task(shirt_input, pants_input, code_text):
    # 提取純數字 ID
    s_id = extract_id(shirt_input)
    p_id = extract_id(pants_input)
    
    if not s_id or not p_id:
        print(f"Skipping Invalid ID: {shirt_input} | {pants_input}")
        return

    print(f"\n>>> Processing: S={s_id}, P={p_id}, Code={code_text}")
    
    # 1. Info
    info_s = get_asset_info(s_id)
    info_p = get_asset_info(p_id)
    total_price = info_s["price"] + info_p["price"]

    # 2. Download
    path_s = download_asset(s_id, "_s")
    path_p = download_asset(p_id, "_p")

    if path_s and path_p:
        # 3. Texture Combine
        final_tex = combine_clothing_torso(path_s, path_p, s_id)
        
        # 4. Render
        output_png = os.path.join(OUTPUT_DIR, f"render_{s_id}.png")
        run_blender(final_tex, path_p, output_png)

        # 5. Overlay
        process_text_overlay(output_png, info_s["creator"], total_price, code_text)
        print(f"V Finished: {output_png}")
    else:
        print("X Download Failed")

# ==================== 主程式 ====================

if __name__ == "__main__":
    if not os.path.exists(INPUT_FILE):
        print(f"Input file not found: {INPUT_FILE}")
        # 預設測試 (如果沒有 input.txt)
        process_single_task("125404284557155", "123335679756498", "TEST_CODE")
    else:
        print(f"Reading from {INPUT_FILE}...")
        with open(INPUT_FILE, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) >= 3:
                    # 依序讀取: 衣服 褲子 Code
                    process_single_task(parts[0], parts[1], parts[2])
    
    print("\n=== BATCH COMPLETE ===")