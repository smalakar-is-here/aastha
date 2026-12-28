# Exact package versions of the Docker image

`base.txt` (without OCR) and `ocr.txt` (the full image) hold every package with its version and checksums. The build stops if a downloaded file differs.
Write them again after a change of a `.in` file, or for newer versions (add `--upgrade`), with [uv](https://docs.astral.sh/uv/), in this folder:

```bash
uv pip compile base.in -o base.txt --generate-hashes --python-version 3.12 --python-platform x86_64-manylinux_2_28
uv pip compile ocr.in -o ocr.txt --generate-hashes --python-version 3.12 --python-platform x86_64-manylinux_2_28 --torch-backend cpu --emit-index-url
```

The offline image of the university server uses `../requirements-serve.lock.txt` instead.
