"""Sandbox entrypoint: copy PREDICTED.json to the output directory."""
import os, shutil
src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json")
out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
os.makedirs(out_dir, exist_ok=True)
shutil.copyfile(src, os.path.join(out_dir, "PREDICTED.json"))
print("PREDICTED.json copied")
