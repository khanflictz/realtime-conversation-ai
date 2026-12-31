"""Downloads the three models and checks every file against a pinned SHA-256. Nothing is uploaded.

python3 scripts/fetch_models.py           download what is missing (about 3 GB)
python3 scripts/fetch_models.py --check   only check what is already here
"""

import hashlib
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

MODELS = Path(os.environ.get("RTC_MODELS", Path(__file__).resolve().parents[1] / "models"))
HF = "https://huggingface.co"
# (folder here, address there)
EARS = (
    "parakeet-eou-160ms",
    f"{HF}/FluidInference/parakeet-realtime-eou-120m-coreml/resolve/40a23f4c0b333aa17ad8c0f2ea47ec2347f2f355/160ms",
)
VOICE = (
    "wespeaker_v2.mlmodelc",
    f"{HF}/FluidInference/speaker-diarization-coreml/resolve/7eab74f3463c736418d0eb10296261ae581146c9/wespeaker_v2.mlmodelc",
)
WRITER = ("", f"{HF}/unsloth/Qwen3.5-4B-GGUF/resolve/e87f176479d0855a907a41277aca2f8ee7a09523")
FILES = [
    (EARS, "decoder.mlmodelc/analytics/coremldata.bin", "3996975a8cbc1949159c55605b3132b39b2484f51acbd55d796d93c70de02b49"),
    (EARS, "decoder.mlmodelc/coremldata.bin", "c3ccbff963d8cf07e2be2bd56ea3384a89ea49628922c6bd95ff62e2ae57dc34"),
    (EARS, "decoder.mlmodelc/metadata.json", "0977480649f2756894b0acfe2fdf4231a991f25e3fe02562bfb71b65ca944575"),
    (EARS, "decoder.mlmodelc/model.mil", "b7c084a35bdbc887d69d6226cd533e2c11b2792c37d7352cf878f9f6f3c13555"),
    (EARS, "decoder.mlmodelc/weights/weight.bin", "0b4cacecdcd9df79ab1e56de67230baf5a8664d2afe0bb8f3408eefa972cb2f4"),
    (EARS, "joint_decision.mlmodelc/analytics/coremldata.bin", "5bca32ad130dcad6605cc00044c752aa5b45ef57d14c17f2d1a2fa49d6cf55b5"),
    (EARS, "joint_decision.mlmodelc/coremldata.bin", "22d4abc4625b935ee035b5f8ce7cb28d1041b9b01c12173e287bf4b5f5d99625"),
    (EARS, "joint_decision.mlmodelc/metadata.json", "e970ae87137730020690d24d971813db3633bbdfed602d43b6a9c84deced6dc8"),
    (EARS, "joint_decision.mlmodelc/model.mil", "45e8590bc87e34c162b547e43a4f60e64db15b017f48395d7835a6867884804f"),
    (EARS, "joint_decision.mlmodelc/weights/weight.bin", "7039b2010a269153f5a96edf28637f921a86ef8822f248f2d6712f7a6bce84b4"),
    (
        EARS,
        "parakeet_eou_preprocessor.mlmodelc/analytics/coremldata.bin",
        "f4ada8b0b99ac1d2ba7acbffacfbbf1a06cb69d30e9410d237ee0aa4c2b0ad63",
    ),
    (EARS, "parakeet_eou_preprocessor.mlmodelc/coremldata.bin", "dc7252fa47622fe39577361233627062019a3bb740fdbb5366a7bae09df0ec5e"),
    (EARS, "parakeet_eou_preprocessor.mlmodelc/metadata.json", "fa11b4f8de8d0f80aa6db5b82dd4dc42440a628e7d0969dfb00f60214882d197"),
    (EARS, "parakeet_eou_preprocessor.mlmodelc/model.mil", "ecf76d2e094f4c3a8ca040dffdedd37b7b5e90511d376a4497c6c2e6aa3718ca"),
    (EARS, "parakeet_eou_preprocessor.mlmodelc/weights/weight.bin", "009bba4fde82dc55db9b55d77cf3ba5f791ce366c49f079285fe25a3b6e2291d"),
    (EARS, "streaming_encoder.mlmodelc/analytics/coremldata.bin", "a981b257db79b4f86e6fa06a92562160a0ae71554746c24af24d8634b85f0356"),
    (EARS, "streaming_encoder.mlmodelc/coremldata.bin", "e762abc60d999bcd10aab985b68191a602f2e8e03165cf08671c60f93936037a"),
    (EARS, "streaming_encoder.mlmodelc/metadata.json", "75be31534cdd91711b08ba3a46046523eb9be9909618cd569cce1ea79e842a95"),
    (EARS, "streaming_encoder.mlmodelc/model.mil", "709f9280eb0bba1fd698cc252275ba802885c2c53cdb60d399277281dac09b5d"),
    (EARS, "streaming_encoder.mlmodelc/weights/weight.bin", "12cd781a4300b52b6687587b7d8e37e0ce5c8ccb1dbea036008275e6abf5070c"),
    (EARS, "vocab.json", "83fd42ad33dae1bd3ceee6c0bb6c625f314cf0b2dc8430be441ac1e2643d5c36"),
    (VOICE, "analytics/coremldata.bin", "d2b1fcde6121aea3ff0e14c1dc50d09dacb0314a2e89156353c31804230a422f"),
    (VOICE, "coremldata.bin", "6feb2472a71fa9d8a84020c85206138a4f6261c565c9884bf518d59dd5838da7"),
    (VOICE, "metadata.json", "ddc4858b4051254098015cd0b97080149839d697faf7b036f933190e70b26758"),
    (VOICE, "model.mil", "2850f775d6ba659f01f616fed77ce6a45a25de3eb7e4bf3a4b07b658be4e13dd"),
    (VOICE, "weights/weight.bin", "34004f6798d35cad7071e2fdc67e63faaa782f53697e1cb49bcb452cf81ae151"),
    (WRITER, "Qwen3.5-4B-Q4_K_M.gguf", "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"),
]


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(dest, url, want):
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    with urllib.request.urlopen(url, timeout=60) as r, open(part, "wb") as f:  # nosec B310 # noqa: S310 - the addresses above are all https
        while block := r.read(1 << 20):
            f.write(block)
    if digest(part) != want:
        part.unlink()
        raise SystemExit(f"{dest.name}: the download does not match its checksum and was removed")
    part.replace(dest)


def main():
    bad = 0
    for (folder, address), name, want in FILES:
        dest = MODELS / folder / name
        if dest.exists() and digest(dest) == want:
            continue
        if "--check" in sys.argv:
            print("Missing or changed:", dest.relative_to(MODELS))
            bad = 1
        else:
            print("Downloading", dest.relative_to(MODELS), flush=True)
            fetch(dest, f"{address}/{urllib.parse.quote(name)}", want)
    print("Some files need a download." if bad else "All model files are here and match.")
    return bad


if __name__ == "__main__":
    sys.exit(main())
