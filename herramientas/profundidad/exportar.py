"""Exporta Depth Anything V2 Small (pesos oficiales, revisión fija) a ONNX. Pide torch y
transformers, que no están en requisitos.txt: se instalan aparte, solo para esto:

  python3 -m venv /tmp/venv_torch
  /tmp/venv_torch/bin/pip install --index-url https://download.pytorch.org/whl/cpu torch
  /tmp/venv_torch/bin/pip install transformers onnx
  /tmp/venv_torch/bin/python herramientas/profundidad/exportar.py
"""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import modelo  # noqa: E402


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    import torch
    from huggingface_hub import hf_hub_download
    from transformers import AutoModelForDepthEstimation
    pesos = hf_hub_download(modelo.REPO_HF, "model.safetensors", revision=modelo.REVISION)
    if sha(pesos) != modelo.SHA_PESOS:
        sys.exit("la huella de model.safetensors no coincide; no se usa")
    m = AutoModelForDepthEstimation.from_pretrained(modelo.REPO_HF, revision=modelo.REVISION).eval()

    class Envoltura(torch.nn.Module):
        def __init__(s, m):
            super().__init__(); s.m = m

        def forward(s, x):
            return s.m(pixel_values=x).predicted_depth

    modelo.RUTA.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(Envoltura(m), torch.randn(1, 3, modelo.LADO, modelo.LADO), str(modelo.RUTA),
                      input_names=["image"], output_names=["depth"], opset_version=17, dynamo=False)
    h = sha(modelo.RUTA)
    print(modelo.RUTA, h, "(igual a la de referencia)" if h == modelo.SHA_ONNX else
          "(distinta de la de referencia: otra versión de torch; los pesos sí son los oficiales)")


if __name__ == "__main__":
    main()
