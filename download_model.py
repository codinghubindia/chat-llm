"""One-time download of the public Qwen weights. The app never needs the network."""
from pathlib import Path
from hashlib import file_digest
from urllib.request import urlopen

NAME = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
MODEL = Path(__file__).resolve().parent / "models" / NAME
URL = f"https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/{NAME}"
SHA256 = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"


def verify(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest() == SHA256


def download():
    MODEL.parent.mkdir(exist_ok=True)
    if MODEL.exists() and verify(MODEL):
        print("Model already installed and verified.")
        return
    temp = MODEL.with_suffix(".part")
    print("Downloading Qwen2.5 1.5B Instruct from Hugging Face (1.12 GB)...")
    with urlopen(URL, timeout=180) as response, temp.open("wb") as out:
        while chunk := response.read(4 * 1024**2):
            out.write(chunk)
            print(f"\r{out.tell()/1e6:.0f} MB downloaded", end="", flush=True)
    if not verify(temp):
        temp.unlink()
        raise RuntimeError("Download failed verification. Please run this script again.")
    temp.replace(MODEL)
    print("\nModel installed and verified.")


if __name__ == "__main__":
    download()
