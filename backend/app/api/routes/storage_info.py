from pathlib import Path
from shutil import disk_usage
from fastapi import APIRouter
from app.api.dependencies import AppSettings, ManagerRole

router = APIRouter(prefix='/storage-info', tags=['storage'])


@router.get('')
def storage_info(settings: AppSettings, _: ManagerRole):
    root = Path(settings.storage_root).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    total, used, free = disk_usage(root)
    return {'total_bytes': total, 'used_bytes': used, 'free_bytes': free}
