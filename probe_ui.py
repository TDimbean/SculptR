import json

import bpy

print(json.dumps({
    "utils": sorted(dir(bpy.utils)),
    "layout": sorted(dir(bpy.types.UILayout)),
    "path": sorted(dir(bpy.path)),
    "app": sorted(n for n in dir(bpy.app) if "image" in n or "icon" in n),
}))
