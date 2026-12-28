"""Runs on a GitHub Actions runner: runner_generate.py jobs/<job>.json <shot id>
RealVisXL V5.0 Lightning (OpenRAIL++) + TAESDXL fast decoder (MIT) via stable-diffusion.cpp on CPU."""
import json, pathlib, sys, time
from huggingface_hub import hf_hub_download
from stable_diffusion_cpp import StableDiffusion
from PIL import Image, ImageFilter

job = pathlib.Path(sys.argv[1]); J = json.loads(job.read_text())
i, s = next((i, s) for i, s in enumerate(J["shots"]) if s["id"] == sys.argv[2])
out = pathlib.Path("output") / job.stem; out.mkdir(parents=True, exist_ok=True)
ckpt = hf_hub_download("SG161222/RealVisXL_V5.0_Lightning", "RealVisXL_V5.0_Lightning_fp16.safetensors")
tae = hf_hub_download("madebyollin/taesdxl", "diffusion_pytorch_model.safetensors")
NEG = "deformed, extra fingers, fused hands, bad anatomy, blurry, text, watermark, logo, modern objects, wristwatch, eyeglasses, zippers, cartoon, painting"
hq = J.get("mode") == "hq" or bool(s.get("negative"))   # cfg>1 doubles the work; only when a negative is needed
t = time.time()
sd = StableDiffusion(model_path=ckpt, taesd_path=tae, wtype="q8_0", n_threads=4)
img = sd.generate_image(prompt=f'{s["prompt"]}. {J.get("style", "")}', negative_prompt=NEG + ", " + s.get("negative", ""),
    width=1024, height=576, sample_steps=s.get("steps", 7 if hq else 6), cfg_scale=s.get("cfg", 1.8 if hq else 1.0),
    sample_method=s.get("method", "dpm++2m"), scheduler=s.get("scheduler", "karras"), seed=s.get("seed", J.get("seed", 1234) + i))[0].convert("RGB")
img = img.resize((2304, 1296), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.5, percent=40, threshold=3))
img.save(out / f'{s["id"]}.jpg', quality=94)
print(s["id"], "total", round(time.time() - t), "s")
