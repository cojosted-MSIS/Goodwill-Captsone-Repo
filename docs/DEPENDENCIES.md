# Dependencies added for the web application

Recorded when a dependency is added. Versions are pinned in `pyproject.toml` where stated.

| Package | Version | License | Why | Added |
|---|---|---|---|---|
| `cryptography` | 50.0.2 (pinned) | Apache-2.0 OR BSD-3-Clause | The server opens notes sealed on a worker's device. The Python standard library has neither RSA-OAEP nor AES-GCM. | Nov 11, 2026, checkpoint 4c |

`cryptography` itself requires two packages, which are installed with it and are not used directly:

| Package | Version installed | License |
|---|---|---|
| `cffi` | 2.1.1 | MIT-0 |
| `pycparser` | 3.12 | BSD-3-Clause |

Licenses were read from each package's installed metadata (`License-Expression`).

## Dictation (add-dictation), optional

`faster-whisper` is an optional extra (`pip install -e .[dictation]`). Without it the app runs and dictation says it is not set up. Installed in this repository's environment on Nov 29, 2026, with the project owner's approval (about 30 seconds). Licenses are from PyPI metadata.

| Package | Version | License | Why |
|---|---|---|---|
| `faster-whisper` | 1.2.1 (pinned) | MIT | Speech to text on the server (Whisper through CTranslate2) |
| `av` (PyAV) | 18.0.0 (pinned) | BSD-3-Clause | Decodes the audio in memory. Pinned below 19: faster-whisper 1.2.1 passes an argument (`metadata_errors`) that PyAV 19 removed, and every transcription failed |

Installed with them, not used directly:

| Package | Version installed | License |
|---|---|---|
| `ctranslate2` | 4.9.1 | MIT |
| `onnxruntime` | 1.32.0 | MIT |
| `numpy` | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| `huggingface-hub` | 2.5.0 | Apache-2.0 |
| `hf-xet` | 1.8.0 | Apache-2.0 |
| `tokenizers` | 0.23.3 | Apache-2.0 |
| `httpx2` | 2.16.2 | BSD-3-Clause |
| `protobuf` | 7.36.2 | BSD-3-Clause |
| `flatbuffers` | 25.12.19 | Apache-2.0 |
| `filelock` | 4.3.2 | MIT |
| `fsspec` | 2026.9.0 | BSD-3-Clause |
| `tqdm` | 4.70.1 | MPL-2.0 AND MIT |

About 90 MB to download. The speech model downloads on first use: `Systran/faster-whisper-base` (MIT, 148 MB, the default) into the Hugging Face cache (`%USERPROFILE%\.cache\huggingface\hub\models--Systran--faster-whisper-base`) unless `dictation.local.download_root` is set. On Windows without Developer Mode the cache stores plain copies instead of links, which works. `small` (about 486 MB) is allowed by config but was not downloaded.
