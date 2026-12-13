"""Browse, download and delete produced files inside the download directory."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app import storage

router = APIRouter()


@router.get('/files')
def api_files() -> dict[str, object]:
    files = storage.list_files()
    return {
        'ok': True,
        'dir': str(storage.download_dir()),
        'count': len(files),
        'total_size': sum(int(item['size']) for item in files),
        'files': files,
    }


@router.get('/files/download')
def api_file_download(path: str = Query(min_length=1)) -> FileResponse:
    try:
        target = storage.safe_join(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not target.is_file():
        raise HTTPException(status_code=404, detail='File not found')
    return FileResponse(target, filename=target.name)


@router.delete('/files')
def api_file_delete(path: str = Query(min_length=1)) -> dict[str, object]:
    try:
        target = storage.safe_join(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not target.is_file():
        raise HTTPException(status_code=404, detail='File not found')
    try:
        target.unlink()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f'Could not delete file: {exc}') from exc
    return {'ok': True, 'deleted': str(Path(target).name)}
