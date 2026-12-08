#!/usr/bin/env python3
"""modal_files.py — F02 KROEGER : serveur de fichiers (herbergement des clips).

POURQUOI
    Les hebergeurs gratuits echouent depuis Modal : catbox/litterbox = 412
    (IP datacenter bloquees), tmpfiles/filebin = page HTML au lieu du fichier,
    gofile/pixeldrain = payant. Solution : on heberge nous-memes sur un Volume
    Modal + endpoint ASGI. Vrai lien direct, sous notre controle, aucun tiers.

ENDPOINTS
    POST /upload   (multipart "file")  -> {"id": nom, "size": octets}
    GET  /dl/<nom>                     -> le fichier (video/mp4, telechargement direct)

Le lien rendu au bot : https://<workspace>--murus-files-api.modal.run/dl/<nom>

Deploiement :
    python -m modal deploy modal_files.py
"""

import modal

app = modal.App("murus-files")
volume = modal.Volume.from_name("murus-files", create_if_missing=True)

image = modal.Image.debian_slim(python_version="3.12").pip_install("fastapi[standard]")


@app.function(image=image, volumes={"/files": volume}, timeout=600)
@modal.asgi_app()
def api():
    import os

    from fastapi import FastAPI, File, UploadFile
    from fastapi.responses import FileResponse

    web = FastAPI()

    @web.get("/")
    def root():
        return {"ok": True, "service": "murus-files"}

    @web.post("/upload")
    async def upload(file: UploadFile = File(...)):
        os.makedirs("/files", exist_ok=True)
        # nom sur : on ne garde que le basename
        name = os.path.basename(file.filename or "clip.mp4")
        dest = os.path.join("/files", name)
        with open(dest, "wb") as fh:
            fh.write(await file.read())
        volume.commit()
        return {"id": name, "size": os.path.getsize(dest)}

    @web.get("/dl/{name}")
    async def dl(name: str):
        path = os.path.join("/files", os.path.basename(name))
        if not os.path.isfile(path):
            return {"error": "not found"}
        return FileResponse(path, media_type="video/mp4", filename=name)

    return web
