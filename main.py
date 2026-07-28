"""
chatwoot-audio — transcodifica áudio para M4A/AAC com faststart.

Motivo de existir: voice notes do Telegram chegam como OGG/Opus. O player do
Chatwoot não consegue calcular a duração de um Ogg no primeiro carregamento
(a duração vive no fim do stream) e o Safari/iOS não toca o container Ogg de
jeito nenhum. Em M4A com `-movflags +faststart` a duração fica nos primeiros
bytes do arquivo, e o formato toca em todo lugar.
"""

import os
import shutil
import subprocess
import tempfile

from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import Response

# ---------------------------------------------------------------- config

# Segredo compartilhado. Se definido, o header X-Auth-Token passa a ser
# obrigatório. Deixe vazio só se o serviço não estiver exposto na internet.
AUTH_TOKEN = os.getenv("AUTH_TOKEN", "")

# Teto de tamanho. A Bot API do Telegram já não entrega acima de 20 MB,
# então 25 MB é folga suficiente.
MAX_BYTES = int(os.getenv("MAX_BYTES", str(25 * 1024 * 1024)))

# Bitrate do AAC. 64k é bom para voz; suba para 96k/128k se for música.
AUDIO_BITRATE = os.getenv("AUDIO_BITRATE", "64k")

# Timeout do ffmpeg, em segundos.
FFMPEG_TIMEOUT = int(os.getenv("FFMPEG_TIMEOUT", "60"))

app = FastAPI(title="chatwoot-audio", version="1.0.0")


def _check_auth(token: str | None) -> None:
    if AUTH_TOKEN and token != AUTH_TOKEN:
        raise HTTPException(status_code=401, detail="token inválido")


# ---------------------------------------------------------------- rotas


@app.get("/health")
def health():
    """Liveness probe. Confirma também que o ffmpeg existe na imagem."""
    return {
        "status": "ok",
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "auth_required": bool(AUTH_TOKEN),
    }


@app.post("/transcode")
async def transcode(
    file: UploadFile = File(...),
    x_auth_token: str | None = Header(default=None),
):
    """
    Recebe um arquivo de áudio (multipart, campo `file`) e devolve M4A/AAC.

    Os headers da resposta são a parte que importa para o n8n: é deles que ele
    tira o mimeType e o fileName do binário. Sem isso, o Chatwoot infere o tipo
    pela extensão e erra (foi assim que o `.oga` virou `audio/opus`).
    """
    _check_auth(x_auth_token)

    data = await file.read()

    if not data:
        raise HTTPException(status_code=400, detail="arquivo vazio")
    if len(data) > MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"arquivo com {len(data)} bytes, limite é {MAX_BYTES}",
        )

    with tempfile.TemporaryDirectory() as workdir:
        src = os.path.join(workdir, "input")
        dst = os.path.join(workdir, "output.m4a")

        with open(src, "wb") as fh:
            fh.write(data)

        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel", "error",
            "-y",
            "-i", src,
            "-vn",                        # descarta vídeo (video_note vira só áudio)
            "-c:a", "aac",
            "-b:a", AUDIO_BITRATE,
            "-movflags", "+faststart",    # moov atom no início = duração imediata
            dst,
        ]

        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=FFMPEG_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise HTTPException(status_code=504, detail="ffmpeg estourou o timeout")

        if proc.returncode != 0:
            raise HTTPException(
                status_code=422,
                detail="ffmpeg falhou: " + proc.stderr.decode(errors="replace")[:500],
            )

        with open(dst, "rb") as fh:
            out = fh.read()

    base = os.path.splitext(os.path.basename(file.filename or "audio"))[0]

    return Response(
        content=out,
        media_type="audio/mp4",
        headers={
            "Content-Disposition": f'attachment; filename="{base}.m4a"',
            "X-Original-Size": str(len(data)),
            "X-Output-Size": str(len(out)),
        },
    )
