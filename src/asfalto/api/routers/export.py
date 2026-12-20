"""GeoJSON and HITL COCO training export endpoints (`/v1/export/geojson`, `/v1/export/training`)."""

from __future__ import annotations

import json
import os
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from asfalto.api.deps import require_api_key
from asfalto.api.errors import ApiError
from asfalto.api.responses import build_geojson_collection, parse_uuid_or_404, remap_roi_y
from asfalto.api.routers.defects import defect_row_to_feature
from asfalto.api.routers.segments import segment_row_to_feature
from asfalto.config import Settings, get_settings
from asfalto.data.classmap import ClassMap, load_class_map
from asfalto.data.coco import build_coco_dataset
from asfalto.db.defects_repo import export_inspection_features, list_reviewed_observations
from asfalto.db.models import InspectionORM
from asfalto.db.session import get_session
from asfalto.ingest.frame_service import image_path_from_uri

router = APIRouter(prefix="/v1", tags=["export"])


@router.get("/export/geojson")
def export_geojson(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    inspection_id: Annotated[str, Query()],
) -> Response:
    """Export all non-rejected defects and ISP segments of an inspection as a `.geojson` file."""
    uid = parse_uuid_or_404(inspection_id, "inspection_id")
    if session.get(InspectionORM, uid) is None:
        raise ApiError(404, "NOT_FOUND", f"Inspection not found: {inspection_id}")

    defects, segments, attrs = export_inspection_features(session, uid)
    features = [defect_row_to_feature(d) for d in defects] + [
        segment_row_to_feature(s) for s in segments
    ]
    fc = build_geojson_collection(request, settings, features, extra_attributions=attrs)
    payload = json.dumps(fc, indent=2) + "\n"
    return Response(
        content=payload,
        media_type="application/geo+json",
        headers={
            "Content-Disposition": f'attachment; filename="inspection_{inspection_id}.geojson"'
        },
    )


def _append_coco_annotation(
    coco_annotations: list[dict[str, Any]],
    row: dict[str, Any],
    *,
    img_id: int,
    cat_id: int,
    eff_h: int,
) -> None:
    x1, y1, x2, y2 = float(row["x1"]), float(row["y1"]), float(row["x2"]), float(row["y2"])
    if str(row["privacy_mode"]) == "roi_crop":
        remapped = remap_roi_y(y1, y2)
        if remapped is None:
            return
        y1, y2 = remapped
    w = int(row["width"])
    px, py = round(x1 * w, 2), round(y1 * eff_h, 2)
    pw, ph = round((x2 - x1) * w, 2), round((y2 - y1) * eff_h, 2)
    coco_annotations.append(
        {
            "id": len(coco_annotations) + 1,
            "image_id": img_id,
            "category_id": cat_id,
            "bbox": [px, py, pw, ph],
            "area": round(pw * ph, 2),
            "iscrowd": 0,
        }
    )


def _assemble_coco_payload(
    rows: list[dict[str, Any]],
    cmap: ClassMap,
) -> tuple[dict[str, Any], dict[str, Path]]:
    frame_to_img_id: dict[str, int] = {}
    coco_images: list[dict[str, Any]] = []
    coco_annotations: list[dict[str, Any]] = []
    files_to_zip: dict[str, Path] = {}

    for row in rows:
        fid = str(row["frame_id"])
        w, h = int(row["width"]), int(row["height"])
        eff_h = (h - h // 2) if str(row["privacy_mode"]) == "roi_crop" else h

        if fid not in frame_to_img_id:
            img_id = len(frame_to_img_id) + 1
            frame_to_img_id[fid] = img_id
            rel_name = f"images/{fid}.jpg"
            coco_images.append({"id": img_id, "file_name": rel_name, "width": w, "height": eff_h})
            img_path = image_path_from_uri(str(row["image_uri"]))
            if img_path.exists():
                files_to_zip[rel_name] = img_path

        try:
            cat_id = cmap.by_name(str(row["cls"])).id
        except KeyError:
            continue
        _append_coco_annotation(
            coco_annotations,
            row,
            img_id=frame_to_img_id[fid],
            cat_id=cat_id,
            eff_h=eff_h,
        )

    coco = build_coco_dataset(
        images=coco_images,
        annotations=coco_annotations,
        categories=cmap.coco_categories(),
        description="asfalto HITL reviewed COCO training export",
        license_name="CC BY-SA 4.0",
    )
    return coco, files_to_zip


@router.get("/export/training", dependencies=[Depends(require_api_key)])
def export_training_coco(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    export_format: Annotated[Literal["coco"], Query(alias="format")] = "coco",
    since: Annotated[datetime | None, Query()] = None,
) -> Response:
    """Export HITL-reviewed (`accepted` and `relabeled`) observations as a COCO ZIP archive."""
    if export_format != "coco":
        raise ApiError(400, "UNSUPPORTED_FORMAT", f"Unsupported export format: {export_format}")
    cmap = load_class_map(settings.configs_dir / "classes.yaml")
    rows = list_reviewed_observations(session, since=since)
    coco, files_to_zip = _assemble_coco_payload(rows, cmap)

    fd, tmp_name = tempfile.mkstemp(suffix=".zip")
    os.close(fd)
    tmp_path = Path(tmp_name)
    with zipfile.ZipFile(tmp_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("annotations.json", json.dumps(coco, indent=2) + "\n")
        for arcname, fpath in sorted(files_to_zip.items()):
            zf.write(fpath, arcname=arcname)

    tasks = BackgroundTasks()
    tasks.add_task(tmp_path.unlink, missing_ok=True)
    return FileResponse(
        path=tmp_path,
        media_type="application/zip",
        filename="asfalto_hitl_coco.zip",
        background=tasks,
    )
