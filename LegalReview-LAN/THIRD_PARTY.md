# Third-party components

This private office handoff includes the complete application source. Dependencies retain their own licenses. License texts accompany the embedded Python ZIP and package wheel metadata; the OCR data license is in `vendor/tessdata/LICENSE`.

| Component | Version / source | License |
| --- | --- | --- |
| Python for Windows x64 | [3.14.7 embedded distribution](https://www.python.org/ftp/python/3.14.7/) | Python Software Foundation |
| Flask | 3.1.3, PyPI wheel | BSD-3-Clause |
| Waitress | 3.0.2, PyPI wheel | ZPL-2.1 |
| PyMuPDF / MuPDF | 1.28.2, PyPI wheel | AGPL-3.0 / commercial alternative |
| ReportLab | 5.0.1, PyPI wheel | BSD |
| Requests | 2.34.2, PyPI wheel | Apache-2.0 |
| Tesseract English data | [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) | Apache-2.0 |
| Ollama | [v0.34.2 Windows release](https://github.com/ollama/ollama/releases/tag/v0.34.2), downloaded during setup | MIT and bundled dependency notices |
| Qwen3.5 4B | [official Ollama tag](https://ollama.com/library/qwen3.5:4b), downloaded during setup | Apache-2.0 |
| MinGW-w64 launcher runtime | Cross-compiled Windows x64 C launcher; license and authors in `vendor/licenses` | ZPL-2.1 and the exceptions described in its license |

The alternative Qwen3 4B Instruct 2507 model was also tested locally. Its [official model card](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) specifies Apache-2.0. Only the selected default model is downloaded by the Windows setup.

To rebuild the native setup launcher on a development Mac/Linux machine with the MinGW-w64 cross compiler, run `bash tools/build_windows_launcher.sh`. The included EXE imports only standard Windows KERNEL32 and MSVCRT libraries; Python, Ollama and OCR are installed by the accompanying setup script.

Transitive Python dependencies are pinned by the included wheel files and `vendor/manifest.json` hashes. The application has no CDN, analytics service, web fonts, or external script dependency. OCR runs through PyMuPDF's bundled Tesseract integration with local English data.

Source references used for implementation:

- [Ollama on Windows](https://docs.ollama.com/windows)
- [Ollama local mode and configuration](https://docs.ollama.com/faq)
- [Ollama structured chat output](https://docs.ollama.com/api/chat)
- [PyMuPDF integrated OCR configuration](https://pymupdf.readthedocs.io/en/latest/installation.html#enabling-integrated-ocr-support)
- [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs), used only by the optional comparison utility.
