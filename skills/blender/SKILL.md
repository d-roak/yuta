---
name: blender
description: Build, light and render a 3D scene in Blender with the Blender CLI, from a blank file to a render or a GLB for the web. Use for product visuals, hero renders, scene mockups, and assets for a site or video.
---

# blender

Read the 3D section of `rules/media.md`. Check `blender --version` and use Poly Haven for HDRIs, textures, and models.

## 1. Plan
Subject, purpose (still, turntable, web asset), target resolution and aspect, matching still bible if one exists. Camera focal length and height. Light plan: HDRI plus key, rim if needed. Materials list. Write it in the reply.

## 2. Scene
- Fresh file. Delete the default cube, light and camera. Set units to metric, scale 1.
- Build the scene with a Python script that uses `bpy`. Run `blender --background --python-exit-code 1 --python scene.py` for a fresh scene, or add `scene.blend` immediately after `--background` to open an existing one. Print object names, dimensions, and camera settings as you go. Save the scene with `bpy.ops.wm.save_as_mainfile`.
- Real dimensions from the spec. A 330ml can is 66 by 115mm.
- Modifiers non-destructive until final. Apply only for export.

## 3. Materials and light
- Principled BSDF. Poly Haven textures for anything with a surface, 2k unless close-up.
- HDRI for ambient at a strength that reads true, rotated so the key direction matches the still bible. One key light with a size that gives the wanted softness. Rim only if the subject merges with the background.
- Colour management AgX (or Filmic on older builds). Never Standard.

## 4. Camera and render
- Camera at a real focal length. Depth of field on purpose, f-stop stated.
- Render preview frames with EEVEE. Use Cycles for the final, with fixed samples, denoising, and the planned resolution and aspect. Run `blender --background scene.blend --render-output //preview- --render-frame 1` to check a frame.
- Output PNG 16-bit for stills going to compositing, JPEG only for previews.

## 5. Export for the web
GLB, draco compressed, textures baked or packed at 2k, y-up, origin at the base. Check it in a viewer before delivering. File size stated.

## 6. Check
Compare the render with the plan and the still bible side by side. Palette, framing, light direction match or the difference is named. Paste render settings.

## Not this skill
- The look the render must match: `brand`, `imagegen`.
- Cutting renders into a piece: `videogen`.
