"""Download and verify the public English model, or fetch the optional test corpus."""

import argparse
import hashlib
import urllib.request
import zipfile

from relay.speech import MODEL, ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", action="store_true")
    args = parser.parse_args()
    if args.samples:
        folder = ROOT / "samples"
        folder.mkdir(exist_ok=True)
        for speaker in ["jackson", "nicolas", "theo", "yweweler"]:
            for n in range(1, 6):
                name = f"{n}_{speaker}_0.wav"
                url = "https://raw.githubusercontent.com/Jakobovski/free-spoken-digit-dataset/master/recordings/"
                print("Fetching", name)
                urllib.request.urlretrieve(url + name, folder / name)
        return
    dest = ROOT / "models"
    dest.mkdir(exist_ok=True)
    archive = dest / (MODEL + ".zip")
    urllib.request.urlretrieve(f"https://alphacephei.com/vosk/models/{MODEL}.zip", archive)
    if (
        hashlib.sha256(archive.read_bytes()).hexdigest()
        != "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498"
    ):
        raise RuntimeError("Unexpected model archive. Check the download.")
    with zipfile.ZipFile(archive) as z:
        z.extractall(dest)
    archive.unlink()
    print("Voice ready.")


if __name__ == "__main__":
    main()
