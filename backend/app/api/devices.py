"""Devices and a proxy to the ESP32-CAM panel (status, threshold settings)."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session, select

from ..db import get_session
from ..models import Device
from ..schemas import DeviceOut

router = APIRouter(prefix="/api")


@router.get("/devices", response_model=list[DeviceOut])
def list_devices(session: Session = Depends(get_session)):
    return session.exec(select(Device).order_by(Device.name)).all()


@router.get("/system")
def system(request: Request):
    return {"ml": request.app.state.pipeline.describe, "queue": request.app.state.worker.queue.qsize()}


def _camera_base(session: Session, device_id: int) -> str:
    dev = session.get(Device, device_id)
    if dev is None:
        raise HTTPException(404)
    if not dev.last_ip:
        raise HTTPException(409, "the camera has not reported in yet, address unknown")
    return f"http://{dev.last_ip}"


async def _proxy(method: str, url: str, json: dict | None = None):
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            r = await client.request(method, url, json=json)
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"camera not responding: {exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        raise HTTPException(502, f"camera returned {r.status_code}")
    return r.json()


@router.get("/devices/{device_id}/camera/status")
async def camera_status(device_id: int, session: Session = Depends(get_session)):
    return await _proxy("GET", _camera_base(session, device_id) + "/status")


@router.get("/devices/{device_id}/camera/config")
async def camera_config(device_id: int, session: Session = Depends(get_session)):
    return await _proxy("GET", _camera_base(session, device_id) + "/config")


@router.post("/devices/{device_id}/camera/config")
async def camera_config_set(device_id: int, body: dict, session: Session = Depends(get_session)):
    return await _proxy("POST", _camera_base(session, device_id) + "/config", json=body)


@router.get("/devices/{device_id}/camera/stream-url")
def camera_stream_url(device_id: int, session: Session = Depends(get_session)):
    base = _camera_base(session, device_id)
    return {"url": base + ":81/stream", "snapshot": base + "/capture"}
