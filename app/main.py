from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pymongo.errors import PyMongoError

from app.api import router as api_router
from app.db import build_mongo_client
from app.settings import get_settings

app = FastAPI(title="ChatFree")
app.include_router(api_router)

OTHER_SERVICE_KEY = "OTROS"
SERVICE_ORDER = ["DIRIGE", "REFLEXION", "COROS", "PREDICACION", OTHER_SERVICE_KEY]
SERVICE_LABELS = {
    "DIRIGE": "Dirige",
    "REFLEXION": "Reflexion",
    "COROS": "Coros",
    "PREDICACION": "Predicacion",
    OTHER_SERVICE_KEY: "Otros servicios",
}


def _classify_service(value: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    if not value:
        return None, None
    raw = value.strip()
    key = raw.upper()
    if key in SERVICE_LABELS:
        return key, key
    return OTHER_SERVICE_KEY, raw


@app.on_event("startup")
async def load_mongo_records() -> None:
    settings = get_settings()
    if not settings.db_name:
        app.state.mongo_client = None
        app.state.member_service_data = None
        return

    app.state.mongo_client = build_mongo_client()
    app.state.member_service_data = None


@app.on_event("shutdown")
async def close_mongo_client() -> None:
    client = getattr(app.state, "mongo_client", None)
    if client is not None:
        await asyncio.to_thread(client.close)


def _build_member_service_data(db) -> dict:
    members = list(
        db["members"].find(
            {},
            {
                "_id": 1,
                "firstName": 1,
                "lastName": 1,
                "dateOfBirth": 1,
            },
        )
    )
    services = list(
        db["services"].find(
            {},
            {
                "member": 1,
                "service": 1,
                "date": 1,
            },
        )
    )

    now = datetime.now(timezone.utc)
    eligible_members: dict = {}
    for m in members:
        dob = m.get("dateOfBirth")
        if not isinstance(dob, datetime):
            continue
        if dob.tzinfo is None:
            dob = dob.replace(tzinfo=timezone.utc)
        age = now.year - dob.year
        if (now.month, now.day) < (dob.month, dob.day):
            age -= 1
        if age >= 45:
            continue
        member_id = m.get("_id")
        eligible_members[member_id] = {
            "firstName": m.get("firstName"),
            "lastName": m.get("lastName"),
            "age": age,
        }

    member_services: dict = {mid: [] for mid in eligible_members.keys()}
    for svc in services:
        member_id = svc.get("member")
        if member_id not in eligible_members:
            continue
        svc_date = svc.get("date")
        if not isinstance(svc_date, datetime):
            continue
        if svc_date.tzinfo is None:
            svc_date = svc_date.replace(tzinfo=timezone.utc)
        bucket, label = _classify_service(svc.get("service"))
        if not bucket:
            continue
        member_services[member_id].append(
            {
                "bucket": bucket,
                "service": label,
                "date": svc_date,
            }
        )

    never_participated = []
    by_service: dict[str, list[dict]] = {k: [] for k in SERVICE_ORDER}

    for member_id, info in eligible_members.items():
        services_list = member_services.get(member_id, [])
        if not services_list:
            never_participated.append(
                {
                    "firstName": info.get("firstName"),
                    "lastName": info.get("lastName"),
                    "age": info.get("age"),
                }
            )
            continue

        services_list.sort(key=lambda x: x["date"])
        service_stats: dict[tuple[str, str], dict] = {}
        for svc in services_list:
            svc_bucket = svc.get("bucket")
            svc_label = svc.get("service")
            if not svc_bucket or not svc_label:
                continue
            stats = service_stats.setdefault(
                (svc_bucket, svc_label), {"count": 0, "last_date": svc.get("date")}
            )
            stats["count"] += 1
            if svc.get("date") and svc.get("date") > stats["last_date"]:
                stats["last_date"] = svc.get("date")

        for (svc_bucket, svc_label), stats in service_stats.items():
            if svc_bucket not in by_service:
                continue
            by_service[svc_bucket].append(
                {
                    "firstName": info.get("firstName"),
                    "lastName": info.get("lastName"),
                    "age": info.get("age"),
                    "service": svc_label,
                    "date": stats["last_date"],
                    "totalServices": stats["count"],
                }
            )

    for key in by_service:
        by_service[key].sort(key=lambda x: x["date"])
    never_participated.sort(key=lambda x: (x.get("lastName") or "", x.get("firstName") or ""))

    def serialize(entries: list[dict]) -> list[dict]:
        out = []
        for e in entries:
            out.append(
                {
                    "firstName": e.get("firstName"),
                    "lastName": e.get("lastName"),
                    "age": e.get("age"),
                    "service": e.get("service"),
                    "date": e.get("date").date().isoformat() if e.get("date") else None,
                    "totalServices": e.get("totalServices", 0),
                }
            )
        return out

    return {
        "generatedAt": now.isoformat(),
        "byService": {k: serialize(by_service[k]) for k in SERVICE_ORDER},
        "never": serialize(never_participated),
    }


async def _fetch_member_service_data() -> dict:
    client = getattr(app.state, "mongo_client", None)
    settings = get_settings()
    if client is None:
        return {"error": "Mongo no configurado."}
    try:
        db = client[settings.db_name]
        data = await asyncio.to_thread(_build_member_service_data, db)
        app.state.member_service_data = data
        return data
    except PyMongoError as exc:
        return {"error": f"Mongo error: {exc}"}


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


def _analysis_html() -> str:
    return """<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <title>Servicios</title>
    <style>
      :root{--bg:#f8f6f2;--card:#ffffff;--text:#1b1b1b;--muted:#6a6259;--accent:#0c6b58;--line:#e7dfd3;}
      *{box-sizing:border-box;}
      body{margin:0;background:var(--bg);color:var(--text);font-family:Arial, sans-serif;}
      .wrap{width:100%;margin:0 auto;padding:18px 12px;}
      .card{width:100%;background:var(--card);border-radius:12px;padding:14px;border:1px solid var(--line);}
      h1{margin:0 0 6px;font-size:24px;}
      .subtitle{margin:0 0 14px;color:var(--muted);font-size:13px;}
      .actions{display:flex;gap:10px;flex-wrap:wrap;margin:10px 0 14px;}
      .btn{background:var(--accent);color:#fff;border:none;border-radius:10px;padding:10px 14px;font-weight:700;cursor:pointer;}
      .grid{display:grid;grid-template-columns:1fr;gap:14px;}
      .section{border:1px solid var(--line);border-radius:10px;padding:10px;background:#fff;}
      .section h3{margin:0 0 8px;font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:0.5px;}
      .table-wrap{overflow-x:auto;}
      table{width:100%;border-collapse:collapse;font-size:13px;min-width:320px;}
      th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;}
      th{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:0.4px;}
      .date-chip{display:inline-block;padding:3px 8px;border-radius:999px;font-size:12px;font-weight:700;color:#3a2f25;}
      .badge{display:inline-block;padding:3px 8px;border-radius:999px;background:#efe6da;color:#6a4b2f;font-size:12px;font-weight:700;}
      .meta{color:var(--muted);font-size:12px;}
      .spinner{width:22px;height:22px;border:4px solid #e6e1d8;border-top:4px solid var(--accent);border-radius:50%;animation:spin 1s linear infinite;margin:10px 0;}
      @keyframes spin{to{transform:rotate(360deg);}}
      @media (max-width:700px){
        h1{font-size:26px;}
        .subtitle{font-size:14px;}
        .card{padding:16px;}
        .grid{grid-template-columns:1fr;}
        table{font-size:14px;min-width:280px;}
        th,td{padding:10px 10px;}
        .btn{width:100%;padding:12px 14px;font-size:15px;}
      }
      @media print{.actions,.spinner,.meta{display:none !important;}.card{border:none;}}
    </style>
  </head>
  <body>
    <div class="wrap">
      <div class="card">
        <h1>Servicios por fecha</h1>
        <p class="subtitle">Menores de 45 anos. Un registro por servicio (ultima fecha por servicio).</p>
        <div class="actions"><button class="btn" id="exportBtn">Exportar PDF</button></div>
        <div id="loading"><div class="spinner"></div><div class="meta">Cargando datos...</div></div>
        <div id="content" style="display:none;">
          <div class="grid">
            <div class="section"><h3>Dirige</h3><div class="table-wrap"><table><thead><tr><th>Nombre</th><th>Edad</th><th>Fecha</th><th>Cant.</th></tr></thead><tbody id="dirigeList"></tbody></table></div></div>
            <div class="section"><h3>Reflexion</h3><div class="table-wrap"><table><thead><tr><th>Nombre</th><th>Edad</th><th>Fecha</th><th>Cant.</th></tr></thead><tbody id="reflexionList"></tbody></table></div></div>
            <div class="section"><h3>Coros</h3><div class="table-wrap"><table><thead><tr><th>Nombre</th><th>Edad</th><th>Fecha</th><th>Cant.</th></tr></thead><tbody id="corosList"></tbody></table></div></div>
            <div class="section"><h3>Predicacion</h3><div class="table-wrap"><table><thead><tr><th>Nombre</th><th>Edad</th><th>Fecha</th><th>Cant.</th></tr></thead><tbody id="predicacionList"></tbody></table></div></div>
            <div class="section"><h3>Otros servicios</h3><div class="table-wrap"><table><thead><tr><th>Nombre</th><th>Edad</th><th>Servicio</th><th>Fecha</th><th>Cant.</th></tr></thead><tbody id="otrosList"></tbody></table></div></div>
          </div>
          <div class="section" style="margin-top:14px;">
            <h3>Nunca participaron</h3>
            <div class="table-wrap"><table><thead><tr><th>Nombre</th><th>Edad</th></tr></thead><tbody id="neverList"></tbody></table></div>
          </div>
        </div>
      </div>
    </div>
    <script>
      const loading = document.getElementById('loading');
      const content = document.getElementById('content');
      function row(html){const tr=document.createElement('tr');tr.innerHTML=html;return tr;}
      function nameText(item){return ((item.firstName||'')+' '+(item.lastName||'')).trim();}
      function badge(count){return '<span class="badge">'+count+'</span>'; }
      function colorForDate(date){let hash=0;for(let i=0;i<date.length;i++){hash=(hash<<5)-hash+date.charCodeAt(i);hash|=0;}const hue=Math.abs(hash)%360;return 'hsl('+hue+',60%,85%)';}
      function dateChip(date){if(!date){return '<span class="date-chip">sin fecha</span>'; }const color=colorForDate(date);return '<span class="date-chip" style="background:'+color+'">'+date+'</span>'; }
      function fillService(id, items){const el=document.getElementById(id);el.innerHTML='';if(!items||items.length===0){el.appendChild(row('<td colspan=4>Sin registros</td>'));return;}items.forEach(item=>{el.appendChild(row('<td>'+nameText(item)+'</td><td>'+(item.age ?? '-')+'</td><td>'+dateChip(item.date)+'</td><td>'+badge(item.totalServices||0)+'</td>'));});}
      function fillOthers(items){const el=document.getElementById('otrosList');el.innerHTML='';if(!items||items.length===0){el.appendChild(row('<td colspan=5>Sin registros</td>'));return;}items.forEach(item=>{el.appendChild(row('<td>'+nameText(item)+'</td><td>'+(item.age ?? '-')+'</td><td>'+item.service+'</td><td>'+dateChip(item.date)+'</td><td>'+badge(item.totalServices||0)+'</td>'));});}
      function fillNever(items){const el=document.getElementById('neverList');el.innerHTML='';if(!items||items.length===0){el.appendChild(row('<td colspan=2>Sin registros</td>'));return;}items.forEach(item=>{el.appendChild(row('<td>'+nameText(item)+'</td><td>'+(item.age ?? '-')+'</td>'));});}
      async function loadData(){
        const res=await fetch('/analysis/data');
        const data=await res.json();
        if(data.error){loading.innerHTML='<div class="meta">'+data.error+'</div>';return;}
        fillService('dirigeList', data.byService.DIRIGE);
        fillService('reflexionList', data.byService.REFLEXION);
        fillService('corosList', data.byService.COROS);
        fillService('predicacionList', data.byService.PREDICACION);
        fillOthers(data.byService.OTROS);
        fillNever(data.never);
        loading.style.display='none';
        content.style.display='block';
      }
      loadData().catch(()=>{loading.innerHTML='<div class="meta">No se pudo cargar los datos.</div>';});
      document.getElementById('exportBtn').addEventListener('click', ()=>{window.print();});
    </script>
  </body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
async def root_html() -> str:
    return _analysis_html()


@app.get("/analysis", response_class=HTMLResponse)
async def analysis_html() -> str:
    return _analysis_html()


@app.get("/analysis/data")
async def analysis_data() -> dict:
    data = getattr(app.state, "member_service_data", None)
    if data and not data.get("error"):
        return data
    return await _fetch_member_service_data()
