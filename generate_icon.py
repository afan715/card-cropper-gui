import os
from PIL import Image, ImageDraw, ImageFilter

def create_monolith_ico(output_filename="monolith.ico"):
    # 锁定当前脚本所在的绝对路径，确保文件一定留在本项目文件夹
    script_dir = os.path.dirname(os.path.abspath(__file__))
    save_path = os.path.join(script_dir, output_filename)
    
    # 创建 256x256 高清画布
    base_size = 256
    img = Image.new("RGBA", (base_size, base_size), (8, 8, 12, 255))
    
    # 1. 绘制白色圣光与底层光晕
    light_layer = Image.new("RGBA", (base_size, base_size), (0, 0, 0, 0))
    light_draw = ImageDraw.Draw(light_layer)
    
    light_beam = [
        (40, 256),     # 左下底角
        (216, 256),    # 右下底角
        (160, 30),     # 右上收束点
        (96, 30)       # 左上收束点
    ]
    
    light_draw.polygon(light_beam, fill=(255, 255, 255, 45))
    light_draw.ellipse([70, 200, 186, 256], fill=(255, 255, 255, 120))
    light_layer = light_layer.filter(ImageFilter.GaussianBlur(radius=12))
    img = Image.alpha_composite(img, light_layer)
    
    # 2. 绘制黑石主体 (Monolith)
    draw = ImageDraw.Draw(img)
    mono_left = 100
    mono_top = 45
    mono_right = 156
    mono_bottom = 215
    
    draw.rectangle(
        [mono_left, mono_top, mono_right, mono_bottom],
        fill=(18, 19, 23, 255),
        outline=None
    )
    
    # 3. 边缘边缘反光
    draw.line([(mono_left, mono_bottom), (mono_right, mono_bottom)], fill=(240, 240, 250, 230), width=2)
    draw.line([(mono_left, mono_top), (mono_left, mono_bottom)], fill=(120, 125, 140, 180), width=1)
    draw.line([(mono_right, mono_top), (mono_right, mono_bottom)], fill=(120, 125, 140, 180), width=1)
    draw.line([(mono_left, mono_top), (mono_right, mono_top)], fill=(80, 85, 95, 150), width=1)

    # 4. 打包导出多尺寸 ICO
    sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(save_path, format="ICO", sizes=sizes)
    print(f"黑石图标生成成功: {save_path}")

if __name__ == "__main__":
    create_monolith_ico()