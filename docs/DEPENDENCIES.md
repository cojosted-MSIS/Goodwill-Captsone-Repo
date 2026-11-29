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

`faster-whisper` is an optional extra (`pip install -e .[dictation]`). Without it the app runs and dictation says it is not set up. It is not installed in this repository's environment until the project owner approves the download. Versions are the latest on PyPI on Nov 29, 2026, for Python 3.13 on 64-bit Windows; licenses are from PyPI metadata.

| Package | Version | License | Why | Download |
|---|---|---|---|---|
| `faster-whisper` | 1.2.1 (pinned) | MIT | Speech to text on the server (Whisper through CTranslate2) | 1.1 MB |

Installed with it, not used directly:

| Package | Version | License | Download |
|---|---|---|---|
| `ctranslate2` | 4.9.1 | MIT | 23.1 MB |
| `av` (PyAV) | 19.0.2 | BSD-3-Clause | 28.2 MB |
| `onnxruntime` | 1.32.0 | MIT | 16.7 MB |
| `numpy` | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | 12.6 MB |
| `hf-xet` | 1.8.0 | Apache-2.0 | 3.9 MB |
| `tokenizers` | 0.23.3 | Apache-2.0 | 2.9 MB |
| `huggingface-hub` | 2.5.0 | Apache-2.0 | 0.9 MB |
| `protobuf` | 7.36.2 | BSD-3-Clause | 0.5 MB |
| `tqdm` | 4.70.1 | MPL-2.0 AND MIT | 0.1 MB |
| `httpx2`, `filelock`, `fsspec`, `tomli`, `flatbuffers`, `coloredlogs`, `humanfriendly`, `sympy`, `mpmath`, `pyreadline3` | latest | BSD-3-Clause, MIT, BSD-3-Clause, MIT, Apache-2.0, MIT, MIT, BSD, BSD-3-Clause, BSD | under 8 MB together |

About 91 MB to download in all (more once unpacked). The speech model downloads on first use: `Systran/faster-whisper-base` (MIT, about 148 MB, the default) or `Systran/faster-whisper-small` (MIT, about 486 MB), into the Hugging Face cache (`%USERPROFILE%\.cache\huggingface\hub`) unless `dictation.local.download_root` is set.
