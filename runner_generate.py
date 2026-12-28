"""Runs on a GitHub Actions runner: runner_generate.py jobs/<job>.json <shot id>
RealVisXL V5.0 Lightning (OpenRAIL++) via stable-diffusion.cpp, then Real-ESRGAN x4 (BSD-3) for sharpness."""
import json, pathlib, sys, time, urllib.request
from huggingface_hub import hf_hub_download
from stable_diffusion_cpp import StableDiffusion
from PIL import Image

job = pathlib.Path(sys.argv[1]); J = json.loads(job.read_text())
i, s = next((i, s) for i, s in enumerate(J["shots"]) if s["id"] == sys.argv[2])
out = pathlib.Path("output") / job.stem; out.mkdir(parents=True, exist_ok=True)
ckpt = hf_hub_download("SG161222/RealVisXL_V5.0_Lightning", "RealVisXL_V5.0_Lightning_fp16.safetensors")
NEG = "deformed, extra fingers, fused hands, bad anatomy, blurry, text, watermark, logo, modern objects, wristwatch, eyeglasses, zippers, cartoon, painting"
t = time.time()
hq = J.get("mode") == "hq" or bool(s.get("negative"))   # cfg>1 doubles the work; only when a negative is needed
sd = StableDiffusion(model_path=ckpt, wtype="q8_0", n_threads=4)
img = sd.generate_image(prompt=f'{s["prompt"]}. {J.get("style", "")}', negative_prompt=NEG + ", " + s.get("negative", ""),
    width=1024, height=576, sample_steps=7 if hq else 5, cfg_scale=1.8 if hq else 1.0, sample_method="dpm++2m", scheduler="karras",
    seed=s.get("seed", J.get("seed", 1234) + i), vae_tiling=True)[0].convert("RGB")
del sd
print("generated in", round(time.time() - t), "s", flush=True)
try:
    import numpy as np, torch
    from spandrel import ModelLoader
    w = pathlib.Path.home() / ".cache/esrgan/x4.pth"
    if not w.exists():
        w.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve("https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth", w)
    net = ModelLoader().load_from_file(str(w)).eval()
    x = torch.from_numpy(np.array(img, np.float32) / 255).permute(2, 0, 1)[None]
    big = torch.zeros(1, 3, x.shape[2] * 4, x.shape[3] * 4); T, P = 256, 16
    with torch.inference_mode():
        for y0 in range(0, x.shape[2], T):
            for x0 in range(0, x.shape[3], T):
                ya, xa = max(0, y0 - P), max(0, x0 - P)
                tile = net(x[:, :, ya:y0 + T + P, xa:x0 + T + P])
                h, wd = min(T, x.shape[2] - y0) * 4, min(T, x.shape[3] - x0) * 4
                big[:, :, y0 * 4:y0 * 4 + h, x0 * 4:x0 * 4 + wd] = tile[:, :, (y0 - ya) * 4:(y0 - ya) * 4 + h, (x0 - xa) * 4:(x0 - xa) * 4 + wd]
    img = Image.fromarray((big[0].permute(1, 2, 0).clamp(0, 1).numpy() * 255).astype("uint8"))
except Exception as ex:
    print("upscaler unavailable, plain resize used:", ex)
img.resize((2304, 1317), Image.LANCZOS).save(out / f'{s["id"]}.jpg', quality=94)
print(s["id"], "total", round(time.time() - t), "s")
