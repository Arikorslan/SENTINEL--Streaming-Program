from fastapi import APIRouter, Depends, HTTPException

from .. import security, settings
from ..runtime import mutation_lock
from .dependencies import admin

router = APIRouter()


@router.get("/api/settings")
def get_settings(who=Depends(admin)):
    return settings.snapshot()


@router.put("/api/settings")
def put_settings(data: settings.Settings, who=Depends(admin)):
    with mutation_lock:
        try:
            # Preserve advanced preferences when an older client submits its smaller form.
            merged = settings.Settings.model_validate(
                {**settings.current.model_dump(), **data.model_dump(exclude_unset=True)}
            )
            settings.save(merged)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
    security.audit(who["username"], "settings_update")
    return settings.snapshot()


@router.get("/api/camera-defaults")
def camera_defaults(who=Depends(admin)):
    values = settings.snapshot()["values"]
    return {
        name: values["default_" + name]
        for name in (
            "recording",
            "motion",
            "ai",
            "fps",
            "motion_threshold",
            "port",
            "onvif_port",
            "usb_index",
            "path",
        )
    }
