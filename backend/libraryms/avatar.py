"""头像只接受裁剪后的图片，解码后以固定尺寸重新编码。"""
import base64
from io import BytesIO

from flask import g, jsonify, request
from flask_cors import cross_origin
from PIL import Image, UnidentifiedImageError

from libraryms import app, db


def avatar_url(raw):
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii") if raw else None


@app.post("/selfavatar")
@cross_origin()
def selfavatar():
    if request.content_length is None or request.content_length > 512 * 1024:
        return jsonify(msg="头像文件过大"), 413
    if request.is_json:
        if request.get_json().get("reset") is not True:
            return jsonify(msg="请明确选择恢复默认头像"), 400
        raw = None
    else:
        file = request.files.get("avatar")
        if not file:
            return jsonify(msg="请选择头像"), 400
        try:
            with Image.open(file.stream, formats=["JPEG", "PNG", "WEBP"]) as image:
                if image.width != image.height or not 32 <= image.width <= 512:
                    return jsonify(msg="头像需要裁剪为正方形"), 400
                image.load()
                thumb = image.convert("RGB").resize((256, 256), Image.Resampling.LANCZOS)
                output = BytesIO()
                thumb.save(output, format="JPEG", quality=85, optimize=True)
                raw = output.getvalue()
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
            return jsonify(msg="图片格式无效"), 400
    g.security.avatar = raw
    db.session.commit()
    return jsonify(avatar=avatar_url(raw))
